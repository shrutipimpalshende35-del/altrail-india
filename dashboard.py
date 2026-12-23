"""Dashboard content and demonstration journey planner controls."""

from collections.abc import Awaitable, Callable
from dataclasses import fields
from datetime import datetime, timedelta

from nicegui import ui
from plotly import graph_objects as go

from .components import action, heading, primary_button, station_label, surface_card
from .demo_data import DEMO_STATIONS
from .services import ApiError, DEFERRED_MESSAGE, planner_from_request
from backend.models import IST
from .state import CLASSES, PREFERENCES, PlannerOptions, validate_search
from .theme import AMBER, DEEP_SLATE, INDIGO, MIDNIGHT_BLUE, TURQUOISE

MUTED = "text-slate-600 dark:text-slate-300"
FEATURES = (
    ("Smart Alternative Finder", "o_alt_route", "Find direct trains and suitable connections automatically."),
    ("Fare Optimization", "o_payments", "Compare fare information when available."),
    ("Journey Time Analysis", "o_schedule", "See how travel and waiting time affect the whole journey."),
    ("Intelligent Connections", "o_hub", "Identify transfers with enough time to change trains."),
)


def railway_network() -> None:
    """Draw a decorative railway schematic without timetable or route data."""
    networks = (
        ([0.5, 2, 3.25, 5, 6.5, 9.5], [1, 1, 2.25, 2.25, 3.75, 3.75], TURQUOISE),
        ([0.8, 2.3, 3.25, 5, 6.25, 8.5, 9.6], [3.2, 3.2, 2.25, 2.25, 1, 1, 2.1], "#A5B4FC"),
        ([4, 5, 5, 6.4, 8], [4.15, 3.15, 2.25, 0.85, 0.85], "#64748B"),
    )
    figure = go.Figure()
    for x, y, colour in networks:
        figure.add_scatter(
            x=x, y=y, mode="lines+markers", hoverinfo="skip",
            line={"color": colour, "width": 3},
            marker={"size": 10, "color": MIDNIGHT_BLUE, "line": {"color": colour, "width": 2}},
        )
    figure.add_scatter(
        x=[5], y=[2.25], mode="markers", hoverinfo="skip",
        marker={"size": 17, "color": MIDNIGHT_BLUE, "line": {"color": AMBER, "width": 3}},
    )
    figure.update_layout(
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis={"visible": False, "fixedrange": True, "range": [0, 10]},
        yaxis={"visible": False, "fixedrange": True, "range": [0.3, 4.6]},
        showlegend=False,
    )
    graph = figure.to_plotly_json()
    graph["config"] = {"staticPlot": True, "displayModeBar": False}
    with ui.element("div").props("aria-hidden=true").classes("w-full min-w-0"):
        ui.plotly(graph).classes("h-32 w-full sm:h-40 xl:h-48")
    ui.label("Illustrative railway network").classes("self-end text-xs font-medium text-slate-300")


def hero() -> None:
    with ui.element("section").classes(
        f"grid w-full min-w-0 items-center gap-4 rounded-2xl border border-indigo-400/25 "
        f"bg-linear-to-br from-[{MIDNIGHT_BLUE}] via-[#111E42] to-[#202768] "
        "p-5 text-white shadow-sm sm:gap-6 sm:p-8 lg:grid-cols-[1.1fr_1fr]"
    ):
        with ui.column().classes("min-w-0 gap-3 sm:gap-4"):
            with ui.row().classes(f"items-center gap-2 text-xs font-bold tracking-wide text-[{TURQUOISE}]"):
                ui.icon("o_route", size="18px").props("aria-hidden=true")
                ui.label("Journey planning")
            heading("Intelligence Behind Every Journey.", level=1).classes(
                "max-w-xl leading-tight sm:text-4xl xl:text-5xl"
            )
            ui.label(
                "Plan rail journeys across India. Explore how connecting trains, travel time, "
                "and fare can shape your choice of route."
            ).classes("max-w-md text-sm leading-relaxed text-slate-200 sm:text-base")
        with ui.column().classes("w-full min-w-0 gap-0"):
            railway_network()


def budget_controls(options):
    """Keep slider, custom rupee amount and optional limit synchronized."""
    updating = False
    initial = options.budget if options.budget is not None and 100 <= options.budget <= 10000 else 1500
    unlimited = ui.switch("No Budget Limit", value=options.budget is None)
    selected = ui.label().classes("font-semibold")
    slider = ui.slider(min=100, max=10000, step=100, value=initial).props('aria-label="Ticket budget (₹)" label-always')
    manual = ui.number("Maximum budget (₹)", value=options.budget, step=0.01).props("outlined")

    def apply(amount):
        nonlocal updating
        if updating:
            return
        updating = True
        try:
            options.budget = amount
            unlimited.set_value(amount is None)
            manual.set_value(amount)
            if amount is not None and 100 <= amount <= 10000 and amount % 100 == 0:
                slider.set_value(amount)
            selected.set_text("No Budget Limit" if amount is None else f"Budget ₹{amount:,.2f}")
        finally:
            updating = False

    slider.on_value_change(lambda event: apply(event.value))
    manual.on_value_change(lambda event: apply(event.value))
    unlimited.on_value_change(lambda event: apply(None if event.value else slider.value))
    with ui.row().classes("w-full gap-2"):
        for amount in (500, 1000, 2000, 5000):
            action(f"₹{amount:,}", lambda value=amount: apply(value))
    ui.label("Total journey fare per passenger, including all train legs. Enter any supported custom amount above or below the slider range.").classes(f"text-xs {MUTED}")
    apply(options.budget)


def journey_planner(
    options: PlannerOptions, *, standalone: bool = False,
    on_search: Callable[[], Awaitable[None]] | None = None,
    on_reset: Callable[[], None] | None = None,
    api=None, station_names=None,
) -> None:
    """Render usable inputs and validate the form without searching trains."""
    with surface_card():
        with ui.column().classes("w-full gap-1"):
            heading("Plan Journey", level=1 if standalone else 2)
            description = ("Scheduled trains · Confirm current fares and seat availability with Indian Railways."
                           if api and api.imported else "Synthetic timetable data · Estimated fares · No seat availability"
                           if api else "Demonstration stations only. Schedules and availability are outside this preview.")
            ui.label(description).classes(f"text-sm {MUTED}")

        station_options = station_names if api else DEMO_STATIONS

        with ui.element("div").classes("grid w-full grid-cols-1 items-center gap-3 md:grid-cols-[1fr_auto_1fr]"):
            source = (
                ui.select(dict(station_options), label="Source station", with_input=True)
                .props("outlined required aria-required=true")
                .classes("w-full min-w-0")
                .bind_value(options, "source")
            )
            swap = (
                ui.button("Swap", icon="o_swap_horiz", color=None)
                .props('flat no-caps aria-label="Swap stations"')
                .classes(
                    f"min-h-11 justify-self-start rounded-xl text-[{INDIGO}] "
                    f"dark:text-[{TURQUOISE}] focus-visible:outline-2 focus-visible:outline-current"
                )
            )
            destination = (
                ui.select(dict(station_options), label="Destination station", with_input=True)
                .props("outlined required aria-required=true")
                .classes("w-full min-w-0")
                .bind_value(options, "destination")
            )

        ui.checkbox("Automatically find alternative routes", value=options.automatic_alternatives).bind_value(
            options, "automatic_alternatives")
        ui.label("Smart Alternative Finder checks connections and eligible alternative stations when needed. Switch off for direct trains only.").classes(f"text-xs {MUTED}")

        with ui.element("div").classes("grid w-full grid-cols-1 items-center gap-3 md:grid-cols-[1fr_auto]"):
            travel_date = (
                ui.input("Journey date")
                .props(f"outlined stack-label type=date required aria-required=true min={datetime.now(IST).date().isoformat()}")
                .classes("w-full min-w-0")
                .bind_value(options, "journey_date")
            )
            searching = False

            async def submit() -> None:
                nonlocal searching
                if searching or submit_button.is_deleted:
                    return
                error = validate_search(options, stations=station_options, today=datetime.now(IST).date())
                status.set_text(error or ("Finding the best routes for you…" if api else DEFERRED_MESSAGE))
                if error:
                    ui.notify(error, type="warning")
                elif on_search:
                    searching = True
                    retry_button.set_visibility(False)
                    submit_button.props("loading aria-busy=true")
                    try:
                        await on_search()
                    except ApiError as failure:
                        if not status.is_deleted:
                            status.set_text(str(failure))
                            retry_button.set_visibility(True)
                    finally:
                        searching = False
                        if not submit_button.is_deleted:
                            submit_button.props(remove="loading aria-busy")

            submit_button = primary_button("Find My Journey", on_click=submit).props("icon=o_search").classes("w-full md:w-auto")

        with ui.expansion("Advanced Options", icon="o_tune", value=False).mark(
                "planner-advanced" if standalone else "dashboard-advanced").classes("w-full rounded-xl border border-slate-300 dark:border-slate-600") as advanced:
            with ui.row().classes("gap-2"):
                for label, offset in (("Today", 0), ("Tomorrow", 1)):
                    action(label, lambda days=offset: travel_date.set_value((datetime.now(IST).date() + timedelta(days=days)).isoformat()))
            if api and api.imported:
                with ui.row().classes("w-full gap-x-5 gap-y-0"):
                    source_city = ui.checkbox("All stations in source city", value=options.source_city).bind_value(options, "source_city")
                    destination_city = ui.checkbox("All stations in destination city", value=options.destination_city).bind_value(options, "destination_city")
                    nearby = ui.checkbox("Include nearby station alternatives", value=options.nearby_alternatives).bind_value(options, "nearby_alternatives")
                ui.label("These choices apply when Smart Alternative Finder is enabled. City mappings and recorded coordinates may be incomplete. Plan ground travel separately. Train changes require the same station.").classes(f"text-xs {MUTED}")
                city_status = ui.label().classes(f"text-xs {MUTED}").props("role=status aria-live=polite")

                def explain_city_mapping():
                    missing = [label for label, field, checkbox in (("source", source, source_city), ("destination", destination, destination_city))
                               if checkbox.value and field.value and not api.station_cities.get(field.value)]
                    message = f"City mapping has not been confirmed for the {' and '.join(missing)} station. The selected station will still be searched." if missing else ""
                    if missing and nearby.value:
                        message += " Nearby stations will also be considered where coordinates are available."
                    city_status.set_text(message)
                    city_status.set_visibility(bool(message))

                for control in (source, destination, source_city, destination_city, nearby):
                    control.on_value_change(explain_city_mapping)
                explain_city_mapping()
            timetable_only = api and api.timetable_only
            if timetable_only:
                ui.label("This snapshot has no verified fares or classes.").classes("p-3 text-sm")
                ui.label("Fare limits cannot confirm affordability for unknown-fare journeys.").classes("p-3 text-sm")
            with ui.column().classes("w-full p-3"):
                budget_controls(options)
            with ui.element("div").classes("grid grid-cols-1 gap-3 p-3 sm:grid-cols-2 lg:grid-cols-3"):
                ui.select(PREFERENCES, label="Travel preference").props("outlined").bind_value(options, "preference")
                filters = (
                    ("Minimum transfer time (minutes)", "min_transfer", 1),
                    ("Maximum journey duration (hours)", "max_duration", 0.5),
                )
                ui.select({i: str(i) for i in range(5)}, label="Maximum train changes",
                          value=options.max_changes if options.max_changes is not None else 2).on_value_change(
                              lambda event: setattr(options, "max_changes", event.value))
                if not timetable_only:
                    ui.select(CLASSES, label="Travel class").props("outlined").bind_value(options, "travel_class")
                else:
                    ui.select(["Any class"], value="Any class", label="Travel class").disable()
                for label, field_name, step in filters:
                    ui.number(label, step=step).props("outlined").bind_value(options, field_name)
                if api and api.imported:
                    ui.select({10: "10 km", 25: "25 km", 50: "50 km", 100: "100 km"},
                              label="Maximum nearby radius", value=options.nearby_radius_km).bind_value(options, "nearby_radius_km").props("outlined")
                    if api.dataset.get("live_provider_available"):
                        ui.checkbox("Check live seat availability").bind_value(options, "check_availability")
                        ui.select(CLASSES[1:], label="Reservation class", value=options.availability_class).bind_value(options, "availability_class")
                        ui.select({"GN": "General", "TQ": "Tatkal", "PT": "Premium Tatkal", "LD": "Ladies"},
                                  label="Reservation quota", value=options.reservation_quota).bind_value(options, "reservation_quota")

        def reset() -> None:
            status.set_text("")
            if on_reset:
                on_reset()
            else:
                defaults = PlannerOptions()
                for field in fields(defaults):
                    setattr(options, field.name, getattr(defaults, field.name))
            ui.notify("Planner filters reset.", type="info")

        def reset_filters() -> None:
            defaults = PlannerOptions(source=options.source, destination=options.destination, journey_date=options.journey_date)
            for item in fields(defaults):
                setattr(options, item.name, getattr(defaults, item.name))
            if on_reset:
                on_reset(filters_only=True)
            if not status.is_deleted:
                status.set_text("Filters reset.")
        with advanced, ui.row().classes("gap-2"):
            ui.button("Reset Filters", icon="o_tune", on_click=reset_filters).props("flat no-caps")
            ui.button("Reset planner", icon="o_restart_alt", on_click=reset).props("flat no-caps")

        status = ui.label().props("role=status aria-live=polite").classes(
            f"empty:hidden rounded-xl bg-teal-50 px-4 py-3 text-sm font-medium text-[{DEEP_SLATE}] "
            "dark:bg-teal-950 dark:text-teal-100"
        )
        retry_button = action("Retry Search", submit).classes("self-start")
        retry_button.set_visibility(False)

        if api and api.imported:
            async def try_example():
                example_button.props("loading aria-busy=true")
                try:
                    data = await api.request("GET", "/journeys/example")
                    if example_button.is_deleted:
                        return
                    example = planner_from_request(data["request"])
                    station_options.update({row["code"]: station_label(row) for row in data["stations"]})
                    for field, choice in ((source, example.source), (destination, example.destination)):
                        field.set_options({**field.options, choice: station_options[choice]}, value=choice)
                    for item in fields(example):
                        if item.name not in ("automatic_alternatives", "source_city", "destination_city", "nearby_alternatives"):
                            setattr(options, item.name, getattr(example, item.name))
                    await submit()
                except ApiError as error:
                    if not status.is_deleted:
                        status.set_text(str(error))
                finally:
                    if not example_button.is_deleted:
                        example_button.props(remove="loading aria-busy")

            with advanced:
                example_button = action("Try verified journey", try_example).classes("self-start")

        def swap_stations() -> None:
            old_source, old_destination = source.value, destination.value
            if api and api.imported:
                for field, choice in ((source, old_destination), (destination, old_source)):
                    if choice in station_options:
                        field.set_options({**field.options, choice: station_options[choice]})
            source.set_value(old_destination)
            destination.set_value(old_source)
            options.source_city, options.destination_city = options.destination_city, options.source_city

        swap.on_click(swap_stations)
        for field in (source, destination, travel_date):
            field.on_value_change(lambda: status.set_text(""))

        if api and api.imported:
            from .components import remote_station_filter
            for field in (source, destination):
                find = remote_station_filter(field, api, station_options, on_error=status.set_text)

                async def initial_matches(callback=find):
                    await callback("", initial=True)
                if not station_options:
                    ui.timer(0.03, initial_matches, once=True)
        elif api:
            if not station_options:
                for field in (source, destination):
                    field.disable()

            async def initial_stations() -> None:
                try:
                    rows = await api.stations()
                except ApiError as failure:
                    if not status.is_deleted:
                        status.set_text(str(failure))
                    return
                fetched = {row["code"]: f"{row['name']} ({row['code']})" for row in rows}
                if status.is_deleted:
                    return
                station_options.clear()
                station_options.update(fetched)
                status.set_text("" if fetched else "No stations are available in the current dataset.")
                for field in (source, destination):
                    field.set_options(dict(station_options), value=field.value if field.value in fetched else None)
                    field.enable()

            # Keep the option order stable while Quasar filters the loaded station catalogue.
            if not station_options:
                ui.timer(0.05, initial_stations, once=True)
            action_button = ui.button("Reload stations", on_click=initial_stations).props("flat no-caps").classes("self-start")
            action_button.bind_visibility_from(source, "enabled", backward=lambda enabled: not enabled)


def feature_cards() -> None:
    with ui.element("section").classes("flex w-full flex-col gap-3"):
        heading("Planning capabilities")
        with ui.element("div").classes("grid w-full grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"):
            for title, icon, description in FEATURES:
                with surface_card().classes("h-full gap-2 sm:p-4"):
                    with ui.element("div").classes(
                        "grid size-10 place-items-center rounded-xl bg-indigo-50 text-indigo-700 "
                        "dark:bg-indigo-950 dark:text-indigo-200"
                    ).props("aria-hidden=true"):
                        ui.icon(icon, size="21px")
                    ui.label(title).props("role=heading aria-level=3").classes("text-sm font-bold")
                    ui.label(description).classes(f"text-sm leading-relaxed {MUTED}")


def recent_journeys(history: list[PlannerOptions], on_history: Callable[[], None] | None) -> None:
    with surface_card().classes("h-full"):
        heading("Recent journeys")
        if history:
            for request in history[:3]:
                ui.label(f"{request.source} → {request.destination} · {request.journey_date}").classes("text-sm font-semibold")
            if on_history:
                ui.button("Open search history", on_click=on_history).props("flat no-caps").classes("self-start")
            return
        with ui.column().classes(
            "w-full items-center gap-2 rounded-xl border border-dashed border-slate-300 "
            "p-5 text-center dark:border-slate-600"
        ):
            ui.icon("o_history", size="27px").classes(MUTED).props("aria-hidden=true")
            ui.label("No recent journeys yet").classes("text-sm font-semibold")
            ui.label("Find your first journey to see it here.").classes(
                f"max-w-sm text-sm {MUTED}"
            )


def about_project(*, standalone: bool = False) -> None:
    with surface_card().classes("h-full"):
        heading("About ALTRAIL INDIA", level=1 if standalone else 2)
        ui.label(
            "Intelligent Alternative Train Route Recommendation System is a third-year B.Tech mini project."
        ).classes(f"text-sm leading-relaxed {MUTED}")
        with ui.row().classes(
            "w-full flex-nowrap items-start gap-2 rounded-xl bg-amber-50 p-3 "
            "text-amber-950 dark:bg-amber-950 dark:text-amber-100"
        ):
            ui.icon("o_info", size="19px").classes("shrink-0").props("aria-hidden=true")
            ui.label(
                "Independent academic project. ALTRAIL INDIA is unaffiliated with Indian Railways "
                "and does not provide official schedules, bookings, or live train availability."
            ).classes("text-sm leading-relaxed")


def dashboard_home(options, history, *, on_search, shortcuts, on_history, api=None, station_names=None) -> None:
    hero()
    journey_planner(options, on_search=on_search, api=api, station_names=station_names)
    if shortcuts:
        with ui.row().classes("w-full gap-2"):
            for label, icon, callback in shortcuts:
                ui.button(label, icon=icon, on_click=callback).props("outline no-caps").classes("min-h-11 rounded-xl")
    feature_cards()
    with ui.element("div").classes("grid w-full grid-cols-1 gap-4 lg:grid-cols-2"):
        recent_journeys(history, on_history)
        about_project()
