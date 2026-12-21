"""Progressively search exact and nearby railway stations within passenger limits."""

from datetime import date, datetime
from time import perf_counter

from algorithms.recommendation import rank_journeys
from database.railway_import import canonical_station
from .journey_service import (IMPORTED_NOTICE, add_imported_stop_details, group_passenger_results,
                              imported_search, station_has_passenger_events)
from .models import Journey, JourneyLeg, RoutePreference
from .nearby import SEARCH_RADII, STATIONS_PER_STAGE, haversine_km, mapped_terminals, nearby_stations, usable_coordinates

TARGET_CHOICES = 5
NEARBY_SECONDS = 12
EXACT_SECONDS = 18
TOTAL_SECONDS = 28


def nearby_rank(rows, request):
    journeys = []
    distances = {}
    by_key = {row["key"]: row for row in rows}
    for row in rows:
        legs = tuple(JourneyLeg(
            train_code=leg["train_code"], train_name=leg["train_name"],
            service_date=date.fromisoformat(leg["service_date"]), source=leg["source"], destination=leg["destination"],
            departure=datetime.fromisoformat(leg["departure"]), arrival=datetime.fromisoformat(leg["arrival"]),
            travel_class=leg["travel_class"], fare_paise=leg["fare_paise"],
        ) for leg in row["legs"])
        journey = Journey(legs)
        journeys.append(journey)
        info = row["nearby"]
        if info["source_distance_km"] is not None and info["destination_distance_km"] is not None:
            distances[journey.key] = info["source_distance_km"] + info["destination_distance_km"]
    ranking = rank_journeys(journeys, request.preference, distance_by_key=distances)
    if request.budget_paise is not None:
        ranking.sort(key=lambda item: item["journey"].fare_paise is None)
    return [{**by_key[item["journey"].key], "score": item["score"], "reason": item["reason"]} for item in ranking]


def candidates_for(connection, code, request_city, request_nearby, radius, notes, *, arriving=False):
    geographic = nearby_stations(connection, code, radius, arriving=arriving) if request_nearby else []
    city = mapped_terminals(connection, code) if request_city or geographic is None else []
    if request_city and not city:
        notes.append(f"No mapped city terminals for {code}; the city search uses the selected station.")
    if geographic is None:
        notes.append(f"No usable coordinates for {code}. " + ("Mapped city terminals can be checked." if city else "Geographic alternatives could not be checked."))
    city_candidates = {}
    origin = connection.execute("SELECT latitude,longitude FROM station_metadata WHERE code=?", (code,)).fetchone()
    # Explicit city searches are independent of the optional geographic radius.
    for station in city:
        if not station_has_passenger_events(connection, {station}, arriving=arriving):
            continue
        target = connection.execute("SELECT latitude,longitude FROM station_metadata WHERE code=?", (station,)).fetchone()
        if origin and target and usable_coordinates(*origin) and usable_coordinates(*target):
            distance = haversine_km(origin, target)
            city_candidates[station] = round(distance, 2) if distance else None
        else:
            city_candidates[station] = None
    if city and not city_candidates:
        notes.append(f"Mapped city terminals for {code} have no recorded {'arrival' if arriving else 'boarding'} services. The selected station remains included.")
    if city_candidates:
        notes.append(f"Checking {len(city_candidates)} mapped city terminal(s) for {code} independently of the nearby radius.")
    return city_candidates, geographic or []


def progressive_search(connection, request, *, include_empty_details=False):
    """Search exact stations first, then a bounded geographic frontier if useful."""
    source, destination = canonical_station(request.source), canonical_station(request.destination)
    started = perf_counter()
    request = request.model_copy(update={"source": source, "destination": destination})
    exact_request = request.model_copy(update={"source_city": False, "destination_city": False})
    exact_deadline = started + EXACT_SECONDS
    smart_default = (request.automatic_alternatives is True and request.preference == RoutePreference.OVERALL
                     and request.budget_paise is None and not request.check_availability)
    exact = None
    if smart_default and request.max_changes:
        direct = imported_search(connection, exact_request.model_copy(update={"max_changes": 0}),
                                 enrich=False, deadline=exact_deadline)
        if len(direct["journeys"]) >= TARGET_CHOICES and not direct["truncated"]:
            exact = direct
    if exact is None:
        exact = imported_search(connection, exact_request, include_empty_details=include_empty_details, enrich=False,
                                deadline=exact_deadline)
    exact_groups = group_passenger_results(exact)
    notes = []
    exact_rows = {row["key"]: row for row in exact["journeys"]}
    alternatives = {}
    source_distances, destination_distances = {source: 0.0}, {destination: 0.0}
    radius_searched = 0
    limit_reached = exact["truncated"]
    enough_direct = exact_groups["distinct_direct_count"] >= TARGET_CHOICES
    city_requested = (request.source_city or request.destination_city) and not (smart_default and enough_direct)
    need_nearby = (exact_groups["distinct_direct_count"] < TARGET_CHOICES or
                   len(exact_groups["journeys"]) < TARGET_CHOICES or city_requested)
    class_unavailable = request.travel_class != "Any class" and not connection.execute("SELECT 1 FROM fares LIMIT 1").fetchone()

    if city_requested or request.nearby_alternatives and need_nearby:
        if not class_unavailable:
            deadline = min(perf_counter() + NEARBY_SECONDS, started + TOTAL_SECONDS)
            origin_city, origin_candidates = candidates_for(connection, source, request.source_city and city_requested,
                                                               request.nearby_alternatives, request.nearby_radius_km, notes)
            target_city, target_candidates = candidates_for(connection, destination, request.destination_city and city_requested,
                                                               request.nearby_alternatives, request.nearby_radius_km, notes, arriving=True)
            source_distances.update(origin_city)
            destination_distances.update(target_city)

            can_board = bool(origin_city or origin_candidates) or station_has_passenger_events(connection, {source})
            can_arrive = bool(target_city or target_candidates) or station_has_passenger_events(connection, {destination}, arriving=True)
            if not can_board or not can_arrive:
                notes.append("The selected station or its supported nearby alternatives have no usable passenger boarding or arrival events. Further expansion on the other end cannot form a journey.")

            def search_selected_terminals(changes):
                nonlocal limit_reached
                stage = imported_search(connection, exact_request.model_copy(update={"max_changes": changes}),
                                        sources=set(source_distances), destinations=set(destination_distances),
                                        enrich=False, deadline=deadline)
                limit_reached |= stage["truncated"]
                for row in stage["journeys"]:
                    first, last = row["legs"][0], row["legs"][-1]
                    if (first["source"], last["destination"]) == (source, destination):
                        continue
                    row["nearby"] = {"requested_source": source, "requested_destination": destination,
                                     "source_distance_km": source_distances[first["source"]],
                                     "destination_distance_km": destination_distances[last["destination"]]}
                    alternatives[row["key"]] = row

            searched_changes = 0
            if (origin_city or target_city) and station_has_passenger_events(connection, set(source_distances)) and station_has_passenger_events(connection, set(destination_distances), arriving=True):
                search_selected_terminals(request.max_changes)
                searched_changes = request.max_changes

            for radius in SEARCH_RADII if request.nearby_alternatives and can_board and can_arrive else ():
                if radius > request.nearby_radius_km:
                    break
                if perf_counter() >= deadline:
                    limit_reached = True
                    notes.append("Nearby search reached its time limit. Other alternatives may exist.")
                    break
                added = False
                for candidates, selected in ((origin_candidates, source_distances), (target_candidates, destination_distances)):
                    batch = [(station, distance) for station, distance in candidates
                             if station not in selected and (distance is None or distance <= radius)][:STATIONS_PER_STAGE]
                    if batch:
                        selected.update(batch)
                        added = True
                expanded_transfer_limit = min(request.max_changes, SEARCH_RADII.index(radius) + 1)
                connecting_needed = request.max_changes and (len(exact_groups["journeys"]) < TARGET_CHOICES or city_requested)
                if not added and (not connecting_needed or expanded_transfer_limit <= searched_changes
                                  or len(source_distances) + len(destination_distances) == 2):
                    continue
                radius_searched = radius
                stages = [0] if added else []
                if connecting_needed:
                    stages.append(expanded_transfer_limit)
                    searched_changes = expanded_transfer_limit
                for changes in stages:
                    if perf_counter() >= deadline:
                        limit_reached = True
                        break
                    search_selected_terminals(changes)
                if len(group_passenger_results({"journeys": list(alternatives.values())})["journeys"]) >= TARGET_CHOICES:
                    notes.append("Nearby expansion stopped after finding suitable alternatives within the closest searched area.")
                    break
            if can_board and can_arrive and (any(code not in source_distances for code, _ in origin_candidates) or any(code not in destination_distances for code, _ in target_candidates)):
                notes.append("Only a bounded selection of nearby stations was checked. Other stations may have suitable journeys.")
                limit_reached = True
    if not need_nearby and request.nearby_alternatives:
        notes.append("Enough exact-station recommendations were found; no nearby expansion was needed.")
    if not request.nearby_alternatives:
        notes.append("Nearby station alternatives were disabled. Selected city-wide searches remain active."
                     if city_requested else "Nearby station alternatives were disabled.")

    ranked_nearby = nearby_rank(list(alternatives.values()), request) if alternatives else []
    rows = [*exact_rows.values(), *ranked_nearby]
    for row in rows:
        row["dataset_notice"] = IMPORTED_NOTICE
    result = {**exact, "journeys": rows, "candidate_count": len(rows), "nearby_count": len(alternatives),
              "truncated": limit_reached, "coverage_notes": notes, "nearby_radius_searched_km": radius_searched,
              "nearby_stations_checked": len(source_distances) + len(destination_distances) - 2}
    if rows:
        result.pop("empty_search", None)
    elif result.get("empty_search") and limit_reached:
        result["empty_search"]["explanation"] += " Search bounds were reached; further feasible routes may exist."
    grouped = group_passenger_results(result)
    add_imported_stop_details(connection, grouped["journeys"])
    return grouped
