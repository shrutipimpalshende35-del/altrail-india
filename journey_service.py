"""Coordinate SQLite timetable retrieval, searches, and ranked results."""

from dataclasses import asdict
from datetime import date, datetime, timedelta
import json

from fastapi.encoders import jsonable_encoder

from algorithms import bfs, dijkstra
from algorithms.graph import build_graph
from algorithms.recommendation import rank_journeys
from algorithms.timetable_graph import TimetableGraph
from algorithms.validation import MAX_CANDIDATES, next_legs, valid_journey
from database.db import connect
from database.repositories import read_fares, read_trains
from .fare_service import fare_options
from .models import INITIAL_RECOMMENDATIONS, IST, Journey, RoutePreference, SearchRequest

DATA_NOTICE = "Demonstration dataset. Train services are synthetic, fares are estimates, and seat availability is unknown."
IMPORTED_NOTICE = "Imported timetable snapshot. Verify schedules with Indian Railways. Live status, availability and fares are unavailable in this snapshot."
ALTERNATIVE_WINDOW = 7
MAX_ALTERNATIVE_DATES = 3


class InvalidSearch(ValueError):
    pass


def direct_journeys(graph, request: SearchRequest) -> tuple[list[Journey], bool]:
    direct = []
    for leg in next_legs(graph, request, ()):
        if leg.destination == request.destination:
            if len(direct) >= MAX_CANDIDATES:
                return direct, True
            direct.append(Journey((leg,)))
    return direct, False


def result_item(journey: Journey, score: float, reason: str) -> dict:
    return jsonable_encoder({
        "key": journey.key,
        "legs": [asdict(leg) for leg in journey.legs],
        "duration_minutes": journey.elapsed,
        "onboard_minutes": journey.onboard,
        "waiting_minutes": journey.waiting,
        "changes": journey.changes,
        "fare_paise": journey.fare_paise,
        "score": score,
        "reason": reason,
    })


def timetable_connects(trains, source, destination) -> bool:
    """Check directed stop order while ignoring dates, fares, and transfer limits."""
    outgoing = {}
    for train in trains.values():
        for first, second in zip(train.stops, train.stops[1:]):
            outgoing.setdefault(first.station_code, set()).add(second.station_code)
    visited = {source}
    pending = [source]
    while pending:
        station = pending.pop()
        if station == destination:
            return True
        new_stations = outgoing.get(station, set()) - visited
        visited.update(new_stations)
        pending.extend(new_stations)
    return False


def empty_search_details(trains, fares, graph, request, *, truncated):
    """Explain the empty result and verify future dates with unchanged filters."""
    if not timetable_connects(trains, request.source, request.destination):
        return {"explanation": (
            f"This synthetic timetable has no scheduled path from {request.source} to {request.destination} "
            "in that direction. Changing the date or filters cannot add a service to this dataset."
        ), "alternative_dates": []}

    if truncated:
        explanation = "The search reached a limit, so it could not determine whether a feasible journey exists."
    elif next(next_legs(graph, request, ()), None) is not None:
        explanation = ("There are eligible boarding options, but none formed a complete journey. "
                       "Check the service days, budget, maximum changes, transfer time and journey duration.")
    else:
        explanation = (f"No boardable synthetic departure from {request.source} matched the selected day, "
                       "class, budget and duration. The timetable requires an estimated fare for each leg.")

    alternatives = []
    days_to_check = min(ALTERNATIVE_WINDOW, (date(2099, 12, 31) - request.journey_date).days)
    for offset in range(1, days_to_check + 1):
        next_date = request.journey_date + timedelta(days=offset)
        nearby = request.model_copy(update={"journey_date": next_date})
        nearby_graph = build_graph(trains, fares, nearby)
        journeys, _ = bfs.find_journeys(nearby_graph, nearby, first_only=True)
        if journeys:
            alternatives.append(next_date)
            if len(alternatives) == MAX_ALTERNATIVE_DATES:
                break
    if not alternatives and days_to_check:
        explanation += f" No matching alternative date was found in the next {days_to_check} days."
    return {"explanation": explanation, "alternative_dates": alternatives}


def search(path, request: SearchRequest, *, include_empty_details: bool = False) -> dict:
    if request.source_city or request.destination_city:
        raise InvalidSearch("City terminal groups are available in imported timetable mode.")
    with connect(path) as connection:
        count = connection.execute("SELECT count(*) FROM stations WHERE code IN (?, ?)",
                                   (request.source, request.destination)).fetchone()[0]
        if count != 2:
            raise InvalidSearch("Choose source and destination stations in the dataset.")
        trains = read_trains(connection)
        fares = fare_options(read_fares(connection, request.travel_class))
    graph = build_graph(trains, fares, request)
    result = search_graph(graph, request)
    if include_empty_details and not result["journeys"]:
        result["empty_search"] = empty_search_details(trains, fares, graph, request, truncated=result["truncated"])
    return result


def search_graph(graph, request: SearchRequest) -> dict:
    """Run the same algorithm pipeline on an already constructed graph."""
    direct, direct_limited = direct_journeys(graph, request)
    if request.automatic_alternatives is True and request.preference == RoutePreference.OVERALL and len(direct) >= 5:
        return format_ranked(direct, request, direct_limited or graph.truncated)
    return ranked_search(graph, request, direct, direct_limited)


def search_candidates(graph, request, direct):
    candidates, bfs_limited = bfs.find_journeys(graph, request)
    fastest, fastest_limited = dijkstra.best_journey(graph, request, criterion="elapsed")
    cheapest, cheapest_limited = dijkstra.best_journey(graph, request, criterion="fare_paise")
    all_candidates = {item.key: item for item in (*direct, *candidates, fastest, cheapest) if item is not None}
    direct_keys = {journey.key for journey in direct}
    checked = [journey for journey in all_candidates.values()
               if journey.key in direct_keys or valid_journey(graph, request, journey)]
    return checked, any((graph.truncated, bfs_limited, fastest_limited, cheapest_limited))


def format_ranked(checked, request, truncated):
    ranking = rank_journeys(checked, request.preference)
    if request.budget_paise is not None:
        ranking.sort(key=lambda item: item["journey"].fare_paise is None)
    return {
        "notice": DATA_NOTICE,
        "truncated": truncated,
        "candidate_count": len(ranking),
        "direct_count": sum(not item["journey"].changes for item in ranking),
        "connecting_count": sum(bool(item["journey"].changes) for item in ranking),
        "has_more_results": False,
        "journeys": [result_item(item["journey"], item["score"], item["reason"]) for item in ranking],
    }


def group_passenger_results(result):
    """Keep the best ranked option for each ordered train combination.

    Raw rows remain available to algorithm callers. Every remaining validated
    option is available as a variation in the passenger-facing result.
    """
    groups = {}
    for row in result["journeys"]:
        legs = row["legs"]
        combination = (tuple((leg["train_code"], leg["service_date"]) for leg in legs),
                       legs[0]["source"], legs[-1]["destination"], row["changes"])
        if combination not in groups:
            groups[combination] = {**row, "transfer_variations": []}
        else:
            groups[combination]["transfer_variations"].append(row)
    recommendations = list(groups.values())
    direct = sum(row["changes"] == 0 and not row.get("nearby") for row in recommendations)
    connecting = sum(row["changes"] > 0 and not row.get("nearby") for row in recommendations)
    nearby = sum(bool(row.get("nearby")) for row in recommendations)
    return {**result, "journeys": recommendations, "distinct_direct_count": direct,
            "distinct_connecting_count": connecting, "distinct_nearby_count": nearby,
            "has_more_results": len(recommendations) > INITIAL_RECOMMENDATIONS}


def ranked_search(graph, request, direct, direct_limited):
    checked, limited = search_candidates(graph, request, direct)
    return format_ranked(checked, request, direct_limited or limited)


def terminal_group(connection, code, include_city):
    row = connection.execute("SELECT city FROM stations WHERE code=?", (code,)).fetchone()
    if row is None:
        raise InvalidSearch(f"Station {code} is missing from the imported directory.")
    if not include_city:
        return {code}
    if not row["city"]:
        return {code}
    return {item[0] for item in connection.execute("SELECT code FROM stations WHERE city=? COLLATE NOCASE", (row["city"],))}


def add_imported_stop_details(connection, journeys):
    """Attach the actual boarding, alighting and passenger-stop sequence."""
    cache = {}
    operating_days = {}
    for journey in (option for group in journeys for option in (group, *group.get("transfer_variations", []))):
        for leg in journey["legs"]:
            key = leg["train_code"], leg["source"], leg["destination"]
            if key not in cache:
                rows = connection.execute(
                    """SELECT s.station_code AS code, names.name, s.arrival, s.departure
                       FROM train_stops s JOIN stations names ON names.code=s.station_code
                       WHERE s.train_code=?
                         AND s.position BETWEEN
                             (SELECT position FROM train_stops WHERE train_code=s.train_code AND station_code=?)
                             AND (SELECT position FROM train_stops WHERE train_code=s.train_code AND station_code=?)
                       ORDER BY s.position""", key,
                ).fetchall()
                if rows:
                    cache[key] = {"source_name": rows[0]["name"], "destination_name": rows[-1]["name"],
                                  "intermediate_stations": [{"code": item["code"], "name": item["name"]}
                                                            for item in rows[1:-1]
                                                            if item["arrival"] != item["departure"]]}
                else:
                    cache[key] = {}
            leg.update(cache[key])
            if leg["train_code"] not in operating_days:
                operating_days[leg["train_code"]] = [item[0] for item in connection.execute(
                    "SELECT weekday FROM service_days WHERE train_code=? ORDER BY weekday", (leg["train_code"],),
                )]
            leg["operating_weekdays"] = operating_days[leg["train_code"]]


def station_has_passenger_events(connection, stations, *, arriving=False):
    return bool(connection.execute(
        """SELECT 1 FROM train_stops s JOIN service_days d ON d.train_code=s.train_code
           WHERE s.station_code IN (SELECT value FROM json_each(?))
             AND (CASE WHEN ? THEN s.arrival ELSE s.departure END) IS NOT NULL
             AND (s.arrival IS NULL OR s.departure IS NULL OR s.arrival<>s.departure) LIMIT 1""",
        (json.dumps(sorted(stations)), arriving),
    ).fetchone())


def imported_search(connection, request, *, include_empty_details=False, measurements=None, passenger=False,
                    sources=None, destinations=None, enrich=True, deadline=None):
    """Search the indexed timetable without loading unrelated routes into memory."""
    from database.railway_import import canonical_station

    source, destination = canonical_station(request.source), canonical_station(request.destination)
    if source == destination:
        raise InvalidSearch("The selected station codes refer to the same station.")
    request = request.model_copy(update={"source": source, "destination": destination})
    sources = sources if sources is not None else terminal_group(connection, source, request.source_city)
    destinations = destinations if destinations is not None else terminal_group(connection, destination, request.destination_city)
    graph = TimetableGraph(connection, request, sources=sources, destinations=destinations, deadline=deadline)
    smaller = None
    needs_fare = request.travel_class != "Any class"
    missing_fares = needs_fare and not connection.execute("SELECT 1 FROM fares LIMIT 1").fetchone()
    if missing_fares:
        result = {"truncated": False, "candidate_count": 0, "has_more_results": False, "journeys": []}
    else:
        direct = [Journey((leg,)) for leg in graph.direct_boardings()
                  if leg.departure.date() == request.journey_date
                  and (request.budget_paise is None or leg.fare_paise is None or leg.fare_paise <= request.budget_paise)]
        # Direct trains are known before the bounded connecting-route search.
        # Keep every discovered valid direct train for ranking and grouping.
        checked = list(direct)
        limited = graph.truncated
        if request.max_changes > 1:
            # Complete the smaller transfer search before the larger graph can consume its limits.
            one_change = request.model_copy(update={"max_changes": 1})
            smaller = TimetableGraph(connection, one_change, sources=sources, destinations=destinations, deadline=deadline)
            alternatives, partial = search_candidates(smaller, one_change, checked)
            checked = [*checked, *alternatives]
            limited |= partial
        if request.max_changes:
            alternatives, partial = search_candidates(graph, request, direct)
            checked.extend(alternatives)
            limited |= partial
        result = format_ranked(checked, request, limited)
    result["notice"] = IMPORTED_NOTICE
    if request.budget_paise is not None:
        for row in result["journeys"]:
            row["budget_status"] = "unconfirmed" if row["fare_paise"] is None else "within_budget"
    if passenger:
        for row in result["journeys"]:
            row["dataset_notice"] = IMPORTED_NOTICE
        result = group_passenger_results(result)
    if enrich:
        add_imported_stop_details(connection, result["journeys"])
    if measurements is not None:
        graphs = [graph] + ([smaller] if smaller else [])
        measurements.update(graph_seconds=sum(item.build_seconds for item in graphs),
                            indexed_stations=sum(len(item.outgoing) for item in graphs),
                            legs=sum(item.edge_count for item in graphs))
    if include_empty_details and not result["journeys"]:
        if missing_fares:
            message = ("This snapshot has no verified fare or class records. Select Any class and remove the budget "
                       "to search the timetable.")
        elif result["truncated"]:
            message = "Search limits were reached. Other journeys may exist in the imported timetable."
        elif not station_has_passenger_events(connection, sources):
            message = (f"The selected origin ({', '.join(sorted(sources))}) has no boardable train schedules "
                       "with recorded operating weekdays in this snapshot.")
        elif not station_has_passenger_events(connection, destinations, arriving=True):
            message = (f"The selected destination ({', '.join(sorted(destinations))}) has no alighting schedules "
                       "with recorded operating weekdays in this snapshot. Select a station with imported passenger schedules.")
        elif not sources & graph.possible_stations(request.max_changes + 1):
            message = (f"The snapshot has no boardable path from {request.source} to {request.destination} "
                       f"within {request.max_changes} train changes. Check the city’s other terminals or allow more changes.")
        elif not next(next_legs(graph, request, ()), None):
            message = (f"No boardable departure from {request.source} matched {request.journey_date:%d %b %Y} "
                       "and the active filters.")
        else:
            message = (f"Departures exist on {request.journey_date:%d %b %Y}, but none reached {request.destination} "
                       f"within {request.max_duration_minutes / 60:g} hours, {request.max_changes} train changes "
                       f"and a minimum {max(20, request.min_transfer_minutes)} minutes per transfer.")
        alternatives = []
        if not missing_fares:
            window = min(ALTERNATIVE_WINDOW, (date(2099, 12, 31) - request.journey_date).days)
            if window:
                future = request.model_copy(update={"journey_date": request.journey_date + timedelta(days=1)})
                future_graph = TimetableGraph(connection, future, departure_days=window,
                                               sources=sources, destinations=destinations)
                date_limit = request.journey_date + timedelta(days=window)
                alternatives = sorted({leg.departure.date() for leg in future_graph.direct_boardings()
                                       if leg.departure.date() <= date_limit and
                                       (request.budget_paise is None or leg.fare_paise is None or leg.fare_paise <= request.budget_paise)})
                if not alternatives:
                    message += f" No direct trip matched these filters in the next {window} days."
        result["empty_search"] = {"explanation": message, "alternative_dates": alternatives[:MAX_ALTERNATIVE_DATES],
                                  "fare_filters_unavailable": bool(missing_fares)}
    return result


def verified_example(connection, *, first_date=None):
    """Prefer a checked connection-only example, with a direct-route fallback."""
    first_date = first_date or datetime.now(IST).date() + timedelta(days=1)
    for source, destination in (("R", "DBRG"), ("PUNE", "AJNI")):
        if connection.execute("SELECT count(*) FROM stations WHERE code IN (?,?)", (source, destination)).fetchone()[0] != 2:
            continue
        for offset in range(ALTERNATIVE_WINDOW):
            request = SearchRequest(source=source, destination=destination, journey_date=first_date + timedelta(days=offset),
                                    max_changes=1)
            direct = imported_search(connection, request.model_copy(update={"max_changes": 0}), passenger=True)
            if direct["journeys"] or direct["truncated"]:
                continue
            outcome = imported_search(connection, request, passenger=True)
            if outcome["journeys"] and not outcome["truncated"] and all(row["changes"] for row in outcome["journeys"]):
                return example_payload(connection, request, outcome["journeys"][0]["legs"][0]["train_code"])
    terminal_pairs = connection.execute(
        """SELECT a.station_code, b.station_code
           FROM trains t JOIN train_stops a ON a.train_code=t.code AND a.position=1
           JOIN train_stops b ON b.train_code=t.code AND b.departure IS NULL
           WHERE EXISTS (SELECT 1 FROM service_days WHERE train_code=t.code)
           ORDER BY t.code LIMIT 12"""
    )
    for source, destination in dict.fromkeys([("PUNE", "CSMT"), *map(tuple, terminal_pairs)]):
        request = SearchRequest(source=source, destination=destination, journey_date=first_date, max_changes=0)
        graph = TimetableGraph(connection, request, departure_days=ALTERNATIVE_WINDOW)
        for leg in graph.direct_boardings():
            if leg.departure.date() >= first_date + timedelta(days=ALTERNATIVE_WINDOW):
                break
            dated = request.model_copy(update={"journey_date": leg.departure.date()})
            return example_payload(connection, dated.model_copy(update={"max_changes": 2}), leg.train_code)
    return None


def example_payload(connection, request, train_code):
    stations = [dict(row) for row in connection.execute(
        "SELECT code, name, city FROM stations WHERE code IN (?, ?)", (request.source, request.destination),
    )]
    return {"request": request, "train_code": train_code, "stations": stations}
