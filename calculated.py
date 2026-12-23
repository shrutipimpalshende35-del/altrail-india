"""Calculated journey pages. All metrics come from the backend response."""

from datetime import date, datetime

from nicegui import ui
from plotly import graph_objects as go
from backend.models import INITIAL_RECOMMENDATIONS, IST

from .components import action, described_value, empty_state, heading, notice, surface_card
from .journeys import duration
from .services import ApiError
from .theme import TURQUOISE

NOTICE = "Synthetic timetable calculations. Fares are estimates and seat availability is unknown."
METRICS = (
    ("fare_paise", "Estimated fare"), ("duration_minutes", "Elapsed"), ("onboard_minutes", "Onboard"),
    ("waiting_minutes", "Waiting"), ("changes", "Changes"),
)


def money(paise):
    return "Estimate unavailable" if paise is None else f"₹{paise // 100:,}.{paise % 100:02}"


def value(row, key):
    number = row[key]
    if key == "fare_paise":
        return money(number)
    if key.endswith("_minutes"):
        return duration(number)
    return str(number)


def date_time(timestamp):
    return datetime.fromisoformat(timestamp).astimezone(IST).strftime("%d %b %Y · %H:%M IST")


def title(row):
    return " → ".join(leg["train_code"] for leg in row["legs"])


def recommendation_labels(result):
    rows = result["journeys"]
    labels = {}
    if not rows:
        return labels
    def mark(row, label):
        labels.setdefault(row["key"], []).append(label)

    exact = [row for row in rows if not row.get("nearby")]
    alternative = [row for row in exact if row["changes"]] or [row for row in rows if row.get("nearby")]
    nearby = [row for row in rows if row.get("nearby")]
    mark(max(exact or rows, key=lambda row: row["score"]), "Best Overall")
    mark(min(rows, key=lambda row: row["duration_minutes"]), "Fastest Journey")
    mark(min(rows, key=lambda row: row["changes"]), "Minimum Transfers")
    if alternative:
        mark(alternative[0], "Best Alternative")
    if nearby:
        radius = result["request"].get("nearby_radius_km", 100)
        geographic = [row for row in nearby if result["request"].get("nearby_alternatives", True)
                      and all(distance is not None and distance <= radius for distance in (
                          row["nearby"]["source_distance_km"], row["nearby"]["destination_distance_km"]))]
        mark((geographic or nearby)[0], "Nearby Station Option" if geographic else "Alternative Station Option")
    quoted = [(fare, row) for row in rows if (fare := verified_fare(row)) is not None]
    if quoted:
        mark(min(quoted, key=lambda item: item[0])[1], "Lowest Fare")
    return labels


def verified_fare(row):
    """Only fresh, complete, validated provider quotes qualify for a fare label."""
    total = row.get("live_fare_paise")
    if total is None:
        return None
    fares = []
    for leg in row["legs"]:
        quote = leg.get("live_quote")
        if not quote or quote.get("fare_paise") is None:
            return None
        age = (datetime.now(IST) - datetime.fromisoformat(quote["observed_at"])).total_seconds()
        if not 0 <= age <= 300:
            return None
        fares.append(quote["fare_paise"])
    return total if fares and sum(fares) == total else None


def why_this_journey(row):
    changes = row["changes"]
    description = f"Rail travel takes {duration(row['duration_minutes'])} with "
    description += "no train changes." if not changes else f"{changes} train change{'s' if changes != 1 else ''} and {duration(row['waiting_minutes'])} scheduled transfer waiting."
    fare = verified_fare(row)
    if fare is not None:
        description += f" Verified enquiry fare {money(fare)}."
    if info := row.get("nearby"):
        for leg, field, requested in ((row["legs"][0], "source", "requested_source"),
                                      (row["legs"][-1], "destination", "requested_destination")):
            if leg[field] != info[requested]:
                distance = info[f"{field}_distance_km"]
                description += f" {leg[field]} is {distance:g} km straight-line from {info[requested]}." if distance is not None else f" Distance to alternative station {leg[field]} is unavailable."
    return description


def metrics(row):
    with ui.element("dl").classes("grid grid-cols-[1fr_auto] gap-x-5 gap-y-1 text-sm"):
        for key, label in METRICS:
            described_value(label, value(row, key))


def station_name(leg, field, station_names):
    return f"{leg.get(field + '_name') or leg[field]} ({leg[field]})" if leg.get(field + "_name") else station_names.get(leg[field], leg[field])


def journey_timeline(row, station_names, *, include_stops=False):
    """Show the rail ride and transfer events using actual dated timetable legs."""
    with ui.timeline().classes("w-full"):
        for index, leg in enumerate(row["legs"]):
            departure = datetime.fromisoformat(leg["departure"])
            arrival = datetime.fromisoformat(leg["arrival"])
            if index:
                previous = datetime.fromisoformat(row["legs"][index - 1]["arrival"])
                wait = int((departure - previous).total_seconds() // 60)
                with ui.timeline_entry("Transfer", icon="o_swap_horiz"):
                    ui.label(f"{station_name(leg, 'source', station_names)} · {duration(wait)} waiting")
                    if wait <= 30:
                        ui.label("Short scheduled connection. Actual transfer conditions are unknown.").classes("text-sm")
            with ui.timeline_entry(f"{leg['train_name']} ({leg['train_code']})", icon="o_train"):
                ui.label(f"Board · {station_name(leg, 'source', station_names)} · {date_time(leg['departure'])}")
                ui.label(f"Arrive · {station_name(leg, 'destination', station_names)} · {date_time(leg['arrival'])}")
                if arrival.date() > departure.date():
                    ui.label("Overnight leg").classes("font-semibold")
                if include_stops and leg.get("operating_weekdays") is not None:
                    weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
                    ui.label("Operates from origin · " + ", ".join(weekdays[day] for day in leg["operating_weekdays"])).classes("text-sm")
                if include_stops and leg.get("intermediate_stations"):
                    ui.label(" · ".join(f"{stop['name']} ({stop['code']})" for stop in leg["intermediate_stations"])).classes("text-sm")
    ui.label(f"Total rail duration · {duration(row['duration_minutes'])}").classes("font-semibold text-sm")


def nearby_details(row):
    info = row.get("nearby")
    if not info:
        return
    first, last = row["legs"][0], row["legs"][-1]
    for label, actual, requested, distance in (
        ("Board instead at", first["source"], info["requested_source"], info["source_distance_km"]),
        ("Arrive instead at", last["destination"], info["requested_destination"], info["destination_distance_km"]),
    ):
        if actual != requested:
            distance_label = f"{distance:g} km straight-line" if distance is not None else "distance unavailable"
            ui.label(f"{label} {actual} · requested {requested} · {distance_label}").classes("text-sm font-semibold")
    ui.label("Arrange ground travel separately. Its time and cost are not included in the rail journey.").classes("text-xs")


def current_availability(row):
    quotes = [leg.get("live_quote") for leg in row["legs"]]
    fresh = []
    for quote in quotes:
        if quote:
            age = (datetime.now(IST) - datetime.fromisoformat(quote["observed_at"])).total_seconds()
            if 0 <= age <= 300:
                fresh.append(quote)
    if len(fresh) == len(quotes) and fresh and all(quote["status"] == "available" for quote in fresh):
        return "available"
    if any(quote["status"] in {"rac", "waitlist", "unavailable"} for quote in fresh):
        return "not_confirmed"
    return "unknown"


def route_card(row, *, station_names, controls, labels=(), show_provenance=False):
    first, last = row["legs"][0], row["legs"][-1]
    with surface_card():
        heading(title(row))
        if show_provenance and row.get("dataset_notice"):
            notice(row["dataset_notice"])
        ui.label(" · ".join(f"{leg['train_name']} ({leg['train_code']})" for leg in row["legs"])).classes("text-sm")
        ui.label(("Alternative boarding or arrival station" if row.get("nearby") else "Direct journey" if not row["changes"] else "Connecting journey") +
                 (" · " + " · ".join(labels) if labels else "")).classes("text-sm font-semibold")
        source = station_names.get(first["source"]) or f"{first.get('source_name') or first['source']} ({first['source']})"
        destination = station_names.get(last["destination"]) or f"{last.get('destination_name') or last['destination']} ({last['destination']})"
        ui.label(f"{source} → {destination}")
        nearby_details(row)
        ui.label(f"{date_time(first['departure'])} → {date_time(last['arrival'])}").classes("text-sm")
        if row["changes"]:
            ui.label("Via " + ", ".join(station_names.get(leg["destination"]) or
                                      f"{leg.get('destination_name') or leg['destination']} ({leg['destination']})"
                                      for leg in row["legs"][:-1]))
        if row.get("transfer_variations"):
            ui.label(f"{len(row['transfer_variations'])} other valid options for these trains in Journey Details.").classes("text-sm")
        ui.label("Why This Journey").classes("font-semibold text-sm")
        ui.label(why_this_journey(row)).classes("text-sm")
        with ui.expansion("Journey timeline", icon="o_route").classes("w-full"):
            journey_timeline(row, station_names, include_stops=True)
            metrics(row)
            ui.label(f"Recommendation score {row['score']:.2f}/100 · {row['reason']}").classes("text-xs")
        if row.get("budget_status") == "unconfirmed":
            notice("Affordability unconfirmed · One or more fare records are unavailable.")
        elif row.get("budget_status") == "within_budget":
            ui.label("Recorded total fare is within your budget.").classes("text-sm font-semibold")
        if row.get("dataset_notice"):
            classes = {leg["travel_class"] for leg in row["legs"] if leg["travel_class"]}
            class_label = " · ".join(sorted(classes)) if classes and all(leg["travel_class"] for leg in row["legs"]) else "Class unverified"
            ui.label(class_label).classes("text-sm")
            availability = current_availability(row)
            ui.label("Seats Available • verified on all legs" if availability == "available" else
                     "Seats not confirmed on all legs" if availability == "not_confirmed" else
                     "Live seat availability unavailable — verify with Indian Railways.").classes("text-sm")
            if (fare := verified_fare(row)) is not None:
                ui.label(f"Recorded enquiry fare {money(fare)} · verify before booking").classes("text-sm")
        with ui.row().classes("gap-2"):
            for label, callback in controls:
                action(label, callback)


def results(result, *, modify, open_preview, card, choose_date, retry_timetable, imported=False, try_example=None,
            retry_search=None, view=None, open_compare=None):
    heading("Search Results", level=1)
    notice("Historical timetable. Verify schedules, fares and availability with Indian Railways." if imported else
           result["notice"] if result else NOTICE)
    with ui.row().classes("gap-2"):
        action("Modify search", modify)
        if open_compare and result and result["journeys"]:
            action("Compare Routes", open_compare, icon="o_compare_arrows")
        if retry_search and result is not None and not result["journeys"]:
            async def retry():
                retry_control.props("loading")
                try:
                    await retry_search()
                finally:
                    if not retry_control.is_deleted:
                        retry_control.props(remove="loading")
            retry_control = action("Retry Search", retry)
        if imported and try_example and (not result or not result["journeys"]):
            async def run_example():
                example_button.disable()
                try:
                    await try_example()
                finally:
                    if not example_button.is_deleted:
                        example_button.enable()
            example_button = action("Try verified journey", run_example)
    if result is None:
        empty_state("No calculated search yet", "Choose stations and a date in the Journey Planner.")
        return
    request = result["request"]
    ui.label(f"{request['source']} → {request['destination']} · {request['journey_date']} · {request['preference']}")
    if request.get("automatic_alternatives") is not None:
        ui.label("Smart Alternative Finder enabled" if request["automatic_alternatives"] else "Direct trains only").classes("text-sm font-semibold")
    if imported:
        if request.get("source_city") or request.get("destination_city"):
            ui.label("City terminal alternatives eligible · Exact boarding and arrival stations are shown on each route.").classes("text-sm")
        ui.label(f"Maximum {request['max_changes']} changes · "
                 f"{request['min_transfer_minutes']} min minimum requested transfer · "
                 f"{request['max_duration_minutes'] / 60:g} h maximum duration").classes("text-sm")
        if request.get("budget_paise") is not None:
            notice(f"Requested budget {money(request['budget_paise'])} per passenger. Unknown fares remain affordability-unconfirmed.")
    if result["truncated"]:
        notice("A search limit was reached. The list may omit feasible journeys.")
    if result.get("coverage_notes"):
        with ui.expansion("Search coverage", icon="o_info_outline").classes("w-full"):
            for message in result["coverage_notes"]:
                ui.label(message).classes("text-sm")
            if result.get("nearby_radius_searched_km"):
                ui.label(f"Nearby stations checked: {result['nearby_stations_checked']} · up to {result['nearby_radius_searched_km']} km straight-line radius.").classes("text-sm")
    if not result["journeys"]:
        details = result.get("empty_search") or {}
        empty_state("No feasible journeys found", details.get(
            "explanation", "Try a different date, class, budget, or transfer limit."
        ))
        if details.get("fare_filters_unavailable"):
            async def retry():
                retry_button.props("loading aria-busy=true")
                try:
                    await retry_timetable(request)
                finally:
                    if not retry_button.is_deleted:
                        retry_button.props(remove="loading aria-busy")
            retry_button = action("Search without fare or class filters", retry).classes("self-start")
        alternatives = details.get("alternative_dates", [])
        if alternatives:
            with surface_card():
                heading("Alternative timetable dates" if imported else "Alternative synthetic travel dates")
                ui.label("Direct timetable checks found these dates." if imported else "Direct and connecting searches found these dates.")
                with ui.row().classes("gap-2"):
                    for day in alternatives:
                        label = date.fromisoformat(day).strftime("%a, %d %b %Y")
                        action(label, lambda selected=day: choose_date(request, selected))
    if result["journeys"]:
        view = view if view is not None else {"kind": "All journeys", "sort": "Recommended"}
        rows = result["journeys"]
        direct_count = sum(row["changes"] == 0 and not row.get("nearby") for row in rows)
        connecting_count = sum(row["changes"] > 0 and not row.get("nearby") for row in rows)
        nearby_count = sum(bool(row.get("nearby")) for row in rows)
        alternative_section = ("Nearby station alternatives" if request.get("nearby_alternatives", True)
                               else "City-terminal alternatives")
        ui.label(f"{direct_count:,} distinct direct · {connecting_count:,} distinct connecting recommendations").classes("font-semibold")
        if nearby_count:
            ui.label(f"{nearby_count:,} {alternative_section.lower()}").classes("font-semibold")
        ui.label("Showing the most relevant distinct journeys first. Highlights reflect routes returned by this search.").classes("text-sm")
        labels = recommendation_labels(result)
        sections = []
        if direct_count:
            sections.append("Direct trains")
        if connecting_count:
            sections.append("Alternative connecting journeys")
        if nearby_count:
            sections.append(alternative_section)
        with ui.tabs(value=view["kind"]).classes("w-full") as tabs:
            for label in ("All journeys", *sections):
                ui.tab(label)
        fare_sort = ["Verified fare"] if any(verified_fare(row) is not None for row in rows) else (
            ["Estimated fare"] if not imported and any(row["fare_paise"] is not None for row in rows) else [])
        sort = ui.select(["Recommended", "Duration", *fare_sort, "Waiting time", "Train changes"],
                         value=view["sort"], label="Sort journeys").props("outlined")

        @ui.refreshable
        def list_routes():
            kind = view["kind"]
            matches = filtered_routes(rows, kind, view["sort"])
            if view["sort"] == "Recommended":
                # Ensure meaningful category highlights are visible within the first ten unique cards.
                matches.sort(key=lambda row: row["key"] not in labels)
            count_key = f"shown_{kind}"
            shown = view.get(count_key, INITIAL_RECOMMENDATIONS)
            visible = matches[:shown]
            ui.label(f"{len(visible)} of {len(matches)} distinct recommendations displayed").classes("text-sm")
            for section in sections if kind == "All journeys" else (kind,):
                selected = filtered_routes(visible, section, "Recommended")
                if selected:
                    heading(section)
                    for row in selected:
                        card(row, labels.get(row["key"], ()))
            if len(visible) < len(matches):
                def show_more():
                    view[count_key] = shown + INITIAL_RECOMMENDATIONS
                    list_routes.refresh()
                action("Show More Journeys", show_more).props(f'aria-label="Show More Journeys — {kind}"')

        def change(field, event):
            view[field] = event.value
            list_routes.refresh()

        tabs.on_value_change(lambda event: change("kind", event))
        sort.on_value_change(lambda event: change("sort", event))
        list_routes()


def filtered_routes(rows, kind, order):
    matches = [row for row in rows if kind == "All journeys"
               or (kind == "Direct trains" and row["changes"] == 0 and not row.get("nearby"))
               or (kind == "Alternative connecting journeys" and row["changes"] > 0 and not row.get("nearby"))
               or (kind in ("Nearby station alternatives", "City-terminal alternatives") and row.get("nearby"))]
    fields = {"Duration": "duration_minutes", "Known fare": "fare_paise", "Estimated fare": "fare_paise",
              "Waiting time": "waiting_minutes", "Train changes": "changes"}
    if order in fields:
        key = fields[order]
        matches.sort(key=lambda row: (row[key] is None, row[key]))
    elif order == "Verified fare":
        matches.sort(key=lambda row: ((fare := verified_fare(row)) is None, fare or 0))
    return matches


def details(row, *, station_names, back, controls, api=None, variant_controls=None):
    heading("Journey Details", level=1)
    notice((row.get("dataset_notice") or NOTICE) if row else NOTICE)
    with ui.row().classes("gap-2"):
        action("Back to previous page", back)
        for label, callback in controls:
            action(label, callback)
    if not row:
        empty_state("No journey selected", "Select a calculated journey to inspect its legs.")
        return
    with surface_card():
        heading(title(row))
        nearby_details(row)
        heading("Why This Journey")
        ui.label(why_this_journey(row))
        with ui.expansion("Journey metrics", icon="o_info_outline").classes("w-full"):
            metrics(row)
        availability = current_availability(row)
        if row.get("dataset_notice") and availability != "available":
            ui.label("Seats not confirmed on all legs" if availability == "not_confirmed" else
                     "Live seat availability unavailable — verify with Indian Railways.").classes("text-sm")
    if row.get("transfer_variations"):
        with surface_card():
            heading("Other valid options for these trains")
            ui.label("These options use the same ordered train numbers with different valid stops, times or fare choices.").classes("text-sm")
            for index, variant in enumerate(row["transfer_variations"], 1):
                legs = variant["legs"]
                via = " → ".join(leg["destination"] for leg in legs[:-1])
                label = f"Option {index} · via {via}" if via else f"Option {index} · {legs[0]['source']} → {legs[-1]['destination']}"
                with ui.expansion(label, icon="o_route").classes("w-full"):
                    metrics(variant)
                    for position, leg in enumerate(legs):
                        if position:
                            wait = datetime.fromisoformat(leg["departure"]) - datetime.fromisoformat(legs[position - 1]["arrival"])
                            ui.label(f"Transfer at {leg['source']} · {duration(int(wait.total_seconds() // 60))} waiting").classes("text-sm font-semibold")
                        ui.label(f"{leg['train_name']} ({leg['train_code']}) · {leg['source']} {date_time(leg['departure'])} → {leg['destination']} {date_time(leg['arrival'])}").classes("text-sm")
                        if leg.get("operating_weekdays") is not None:
                            weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
                            ui.label("Operates from origin · " + ", ".join(weekdays[day] for day in leg["operating_weekdays"])).classes("text-sm")
                        if leg.get("intermediate_stations"):
                            ui.label(" · ".join(f"{stop['name']} ({stop['code']})" for stop in leg["intermediate_stations"])).classes("text-sm")
                    if variant.get("budget_status") == "unconfirmed":
                        ui.label("Affordability unconfirmed · Fare unavailable").classes("text-sm")
                    if variant_controls:
                        with ui.row().classes("gap-2"):
                            for text, callback in variant_controls(variant):
                                action(text, callback)
    with surface_card():
        heading("Station timeline and fare information" if row.get("dataset_notice")
                else "Station timeline and estimated fare breakdown")
        journey_timeline(row, station_names)
        with ui.expansion("Intermediate stops, weekdays and fares", icon="o_info_outline").classes("w-full"):
            for leg in row["legs"]:
                ui.label(f"{leg['train_name']} ({leg['train_code']})").classes("font-semibold")
                fare_text = f"{money(leg['fare_paise'])} estimated" if leg["fare_paise"] is not None else "Fare unavailable"
                ui.label(f"{leg['travel_class'] or 'Class unverified'} · {fare_text}")
                if leg.get("operating_weekdays") is not None:
                    weekdays = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
                    ui.label("Operates from origin · " + ", ".join(weekdays[day] for day in leg["operating_weekdays"])).classes("text-sm")
                if leg.get("intermediate_stations"):
                    ui.label(" · ".join(f"{stop['name']} ({stop['code']})" for stop in leg["intermediate_stations"])).classes("text-sm")
                if quote := leg.get("live_quote"):
                    ui.label(f"Recorded enquiry · {quote['status']} · {quote['travel_class']} · {date_time(quote['observed_at'])}").classes("text-sm")
                    if quote.get("fare_paise") is not None:
                        ui.label(f"Recorded enquiry fare {money(quote['fare_paise'])}").classes("text-sm")
    if api and api.imported and row.get("dataset_notice"):
        from .connected_pages import remote_panel
        from .route_map import journey_route

        async def route_segments():
            return [(leg, await api.request("GET", f"/trains/{leg['train_code']}/schedule")) for leg in row["legs"]]

        with ui.expansion("Railway route map", icon="o_map").classes("w-full"):
            remote_panel(route_segments, journey_route)


def comparison(selections, *, remove, open_results, open_preview, refresh, default_notice=None):
    heading("Compare Routes", level=1)
    notices = {row.get("dataset_notice") or NOTICE for row, _ in selections}
    for dataset_notice in sorted(notices) or [default_notice or NOTICE]:
        notice(dataset_notice)
    with ui.row().classes("gap-2"):
        action("Browse calculated results", open_results)
        action("Browse demo journeys", open_preview)
    if not selections:
        empty_state("No journeys selected", "Add up to three calculated journeys from Search Results.")
        return
    comparable = len({cohort for _, cohort in selections}) == 1 and selections[0][1] is not None
    if not comparable:
        ui.label("Scores are omitted because these journeys come from different or unknown candidate sets.")
    fields = [(key, label) for key, label in METRICS if key != "onboard_minutes"]
    if comparable:
        fields.append(("score", "Score / 100"))
    columns = [{"name": "journey", "field": "journey", "label": "Journey", "align": "left"}]
    columns.extend({"name": key, "label": label, "field": key} for key, label in fields)
    records = []
    for index, (row, _) in enumerate(selections, 1):
        def remove_item(key=row["key"]):
            remove(key)
            refresh()
        action(f"Remove {title(row)}", remove_item).classes("self-start")
        records.append({"journey": f"{index}. {title(row)}",
                        **{key: value(row, key) for key, _ in fields}})
    with surface_card().classes("max-md:hidden overflow-hidden"):
        ui.table(columns=columns, rows=records, row_key="journey").classes("w-full")
    with ui.column().classes("w-full md:hidden"):
        for record in records:
            with surface_card():
                heading(record["journey"])
                with ui.element("dl").classes("grid grid-cols-[1fr_auto] gap-2 text-sm"):
                    for key, label in fields:
                        described_value(label, record[key])
    with surface_card():
        chart = go.Figure(go.Bar(
            y=[str(i) for i in range(1, len(selections) + 1)],
            x=[row["duration_minutes"] for row, _ in selections], orientation="h", marker_color=TURQUOISE,
        ))
        chart.update_layout(template="plotly_dark", title="Elapsed time in minutes", margin=dict(l=30, r=15, t=45, b=35))
        ui.plotly(chart).classes("h-64 w-full min-w-0")


async def save(api, history_id, key):
    if not api.user or history_id is None:
        ui.notify("Sign in, then run the search to save its results.", type="warning")
        return
    try:
        await api.request("POST", "/saved", body={"history_id": history_id, "journey_key": key})
        ui.notify("Journey saved to your account.", type="positive")
    except ApiError as error:
        ui.notify(str(error), type="warning")
