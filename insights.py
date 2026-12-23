"""Train exploration, analytical previews, and project help."""

from collections import Counter

from nicegui import ui
from plotly import graph_objects as go

from .components import MUTED, action, empty_state, heading, notice, surface_card
from .dashboard import about_project
from .demo_data import DEMO_NOTICE, DEMO_STATIONS, JOURNEYS, TRAINS
from .journeys import route_name
from .theme import TURQUOISE


def explore_trains() -> None:
    heading("Explore Trains", level=1)
    notice(DEMO_NOTICE)
    with surface_card():
        with ui.element("div").classes("grid gap-3 sm:grid-cols-2"):
            query = ui.input("Train name or number").props("outlined clearable")
            station = ui.select({"": "Any station", **DEMO_STATIONS}, label="Station", value="").props("outlined")

    @ui.refreshable
    def matches() -> None:
        term = (query.value or "").strip().lower()
        trains = [
            leg for leg in TRAINS if term in f"{leg.name} {leg.number}".lower()
            and (not station.value or station.value in (leg.source, leg.destination))
        ]
        if not trains:
            empty_state("No sample trains found", "Try another train name, number, or station.")
        for leg in trains:
            with surface_card():
                heading(f"{leg.name} · {leg.number}")
                ui.label(f"{DEMO_STATIONS[leg.source]} → {DEMO_STATIONS[leg.destination]}").classes(f"text-sm {MUTED}")
                with ui.expansion("Sample schedule", icon="o_schedule").classes("w-full"):
                    ui.label(f"Board · {leg.departure:%d %b %Y at %H:%M} IST").classes("px-3 py-1")
                    ui.label(f"Arrive · {leg.arrival:%d %b %Y at %H:%M} IST").classes("px-3 py-1")

    query.on_value_change(lambda: matches.refresh())
    station.on_value_change(lambda: matches.refresh())
    matches()


def analytics(state) -> None:
    heading("Analytics", level=1)
    ui.label("Search charts reflect requests in this session. Operational reporting requires backend data.").classes(
        f"text-sm {MUTED}"
    )
    demo = ui.switch("Show fictional fare and journey examples")

    @ui.refreshable
    def charts() -> None:
        history = state.history
        fares = [journey.fare for journey in JOURNEYS.values() if journey.fare is not None]
        panels = (
            ("Journey search trends", dict(sorted(Counter(item.journey_date for item in history).items())), "Requests by intended travel date"),
            ("Popular stations", Counter(DEMO_STATIONS[code] for item in history for code in (item.source, item.destination)), "Appearances in session requests"),
            ("Route preferences", Counter(item.preference for item in history), "Preference selected on each request"),
            ("Average estimated fare", {"Demo mean": round(sum(fares) / len(fares), 2)} if demo.value else {}, "Fictional estimated fare, ₹"),
            ("Journey duration comparison", {route_name(item): item.duration for item in JOURNEYS.values()} if demo.value else {}, "Fictional journey duration in minutes"),
            ("Transfer analysis", {route_name(item): item.waiting for item in JOURNEYS.values()} if demo.value else {}, "Fictional waiting time in minutes"),
        )
        if demo.value:
            notice(DEMO_NOTICE)
        with ui.element("div").classes("grid w-full min-w-0 gap-4 lg:grid-cols-2"):
            for title, data, description in panels:
                with surface_card():
                    heading(title)
                    if not data:
                        empty_state("No data available", "Submit a journey request or enable the fictional examples where applicable.")
                        continue
                    figure = go.Figure(go.Bar(
                        x=list(data.values()), y=list(data), orientation="h", marker_color=TURQUOISE
                    ))
                    figure.update_layout(
                        template="plotly_dark", margin={"l": 8, "r": 12, "t": 10, "b": 45},
                        xaxis={"title": description, "rangemode": "tozero"}, yaxis={"automargin": True},
                    )
                    ui.plotly(figure).classes("h-64 w-full min-w-0")

    demo.on_value_change(lambda: charts.refresh())
    charts()


def help_and_about(*, integrated: bool = False, api=None, open_preview=None) -> None:
    about_project(standalone=True)
    with surface_card():
        heading("Why ALTRAIL INDIA?")
        ui.label("A train may not run directly between two stations, and checking separate schedules makes it hard to judge whether a connection is practical.")
        ui.label("The route service checks station order and transfer times, then compares estimated fare, elapsed travel time, waiting, and changes."
                 if integrated else "The project will discover valid journeys and compare estimated fare, elapsed travel time, transfer waiting, and train changes. A future route service will validate station order and transfer times before displaying recommendations.")
        heading("How Smart Alternative Finder works")
        ui.label("Breadth-first search (BFS) explores possible connections by the number of trains boarded. Dijkstra’s algorithm finds a shortest path through scheduled events with non-negative travel and waiting times.")
        ui.label("The recommendation compares duration, waiting, changes and available fare data using documented weights. Travellers can prioritise a single factor in Advanced Options.")
        if open_preview:
            action("Open demo preview", open_preview)
    with surface_card():
        heading("Frequently asked questions")
        for question, answer in (
            ("Can I book a ticket here?", "Ticket booking is outside the scope of this independent academic project."),
            ("Is the demo schedule accurate?", "The demo trains, fares, times and scores are fictional. Use official railway sources for travel decisions."),
            ("Why does a normal search show no results?", "Check the search explanation for timetable coverage, operating days, filters and search limits."
             if integrated else "The planner validates your request today. The timetable and route service will be connected during backend development."),
            ("Are saved journeys permanent?", "Signed-in saved journeys and search history persist in SQLite."
             if integrated else "Saved journeys, history and guest settings last for this open page session."),
        ):
            with ui.expansion(question, icon="o_help_outline").classes("w-full"):
                ui.label(answer).classes(f"p-3 text-sm {MUTED}")
    if api:
        from .connected_pages import remote_panel

        def show_dataset(health):
            ui.label(health.get("dataset_notice", "Timetable source unavailable."))
            if health.get("dataset_mode") == "imported":
                info = health["dataset"]
                ui.link("Timetable snapshot source", info["source"], new_tab=True)
                ui.label(f"Imported {info['imported_at'][:10]} UTC · Collection date unverified")
                counts = info.get("counts", {})
                ui.label(f"{counts.get('stations', 0):,} directory stations · {health.get('routable_stations', 0):,} routable stations · {counts.get('searchable_trains', 0):,} searchable trains")
                ui.label(f"{counts.get('stations', 0) - health.get('routable_stations', 0):,} directory stations without recorded passenger schedules")
                directory = info.get("station_directory")
                if directory:
                    ui.link("Supplementary station directory · BharatAtlas (CC BY 4.0)", directory["source"], new_tab=True)
                    ui.label("Station names and locations are historical directory records. Timetable coverage depends on the separately imported train schedules.")

        with surface_card():
            heading("Timetable source and coverage")
            remote_panel(lambda: api.request("GET", "/health"), show_dataset)

        def show_enquiries(info):
            ui.label(info["message"])
            for name, url in info["official_enquiries"].items():
                ui.link(name, url, new_tab=True)

        with surface_card():
            heading("Official railway enquiries")
            remote_panel(lambda: api.request("GET", "/railway/live"), show_enquiries)
