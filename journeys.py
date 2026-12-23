"""Search results, sample journey details, and comparison views."""

from collections.abc import Callable, Iterable

from nicegui import ui
from plotly import graph_objects as go

from .components import MUTED, action, described_value, empty_state, heading, notice, primary_button, surface_card
from .demo_data import DEMO_NOTICE, DEMO_STATIONS, JOURNEYS, Journey
from .services import DEFERRED_MESSAGE
from .state import SessionState
from .theme import INDIGO, TURQUOISE

SORT_ORDERS = ("Recommended", "Fastest", "Lowest fare", "Fewest changes", "Least waiting")


def duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return f"{hours}h {rest:02d}m" if hours else f"{rest}m"


def fare(amount: int | None) -> str:
    return "Unavailable" if amount is None else f"₹{amount:,}"


def route_name(journey: Journey) -> str:
    return journey.legs[0].name


def select_journeys(
    journeys: Iterable[Journey], *, order: str = SORT_ORDERS[0],
    budget: float | None = None, changes: int | None = None,
    max_wait: float | None = None,
) -> list[Journey]:
    sort_by = {
        "Recommended": lambda item: -item.score,
        "Fastest": lambda item: item.duration,
        "Lowest fare": lambda item: item.fare if item.fare is not None else float("inf"),
        "Fewest changes": lambda item: item.changes,
        "Least waiting": lambda item: item.waiting,
    }
    matching = [
        item for item in journeys
        if (budget is None or (item.fare is not None and item.fare <= budget))
        and (changes is None or item.changes <= changes)
        and (max_wait is None or item.waiting <= max_wait)
    ]
    return sorted(matching, key=sort_by[order])


def preview_actions(state: SessionState, journey: Journey, *, refresh_saved=None) -> None:
    def compare() -> None:
        message = state.add_to_comparison(journey.key)
        ui.notify(message, type="positive" if message.startswith("Journey added") else "warning")

    def save() -> None:
        if journey.key in state.saved:
            ui.notify("This demo journey is already saved.", type="info")
            return
        state.saved.append(journey.key)
        ui.notify("Demo journey saved for this session.", type="positive")
        if refresh_saved:
            refresh_saved()

    action("Compare Route", compare, icon="o_compare_arrows")
    action("Save Journey", save, icon="o_bookmark_border")


def journey_card(
    journey: Journey, state: SessionState, on_detail: Callable[[str], None], *,
    on_remove: Callable[[], None] | None = None,
) -> None:
    first, last = journey.legs[0], journey.legs[-1]
    with surface_card():
        with ui.row().classes("w-full items-center justify-between gap-2"):
            heading(route_name(journey))
            ui.label(journey.recommendation).classes(
                "rounded-full bg-teal-50 px-3 py-1 text-xs font-bold text-teal-900 dark:bg-teal-950 dark:text-teal-100"
            )
        ui.label(" · ".join(f"{leg.name} ({leg.number})" for leg in journey.legs)).classes(f"text-sm {MUTED}")
        with ui.element("div").classes("grid gap-2 sm:grid-cols-2"):
            ui.label(f"Departure · {first.source} · {first.departure:%d %b, %H:%M}").classes("font-semibold")
            ui.label(f"Arrival · {last.destination} · {last.arrival:%d %b, %H:%M}").classes("font-semibold")
        ui.label(
            f"{duration(journey.duration)} duration · {journey.changes} changes · "
            f"{duration(journey.waiting)} waiting · Estimated fare {fare(journey.fare)}"
        ).classes("text-sm")
        if journey.changes:
            ui.label("Transfer · " + ", ".join(
                f"{DEMO_STATIONS[leg.destination]} ({duration(wait)})"
                for leg, wait in zip(journey.legs, journey.transfers)
            )).classes(f"text-sm {MUTED}")
        with ui.row().classes("gap-2"):
            primary_button("View Journey", on_click=lambda: on_detail(journey.key))
            if on_remove is None:
                preview_actions(state, journey)
            else:
                action("Remove", on_remove, icon="o_delete_outline")


def search_results(state, *, modify, open_preview, on_detail, open_compare, close_preview) -> None:
    heading("Search Results", level=1)
    with surface_card():
        heading("Journey search summary")
        request = state.history[0] if state.history else None
        if request:
            ui.label(
                f"{DEMO_STATIONS[request.source]} → {DEMO_STATIONS[request.destination]} · {request.journey_date}"
            ).classes("font-semibold")
            ui.label(f"{request.travel_class} · {request.preference}").classes(f"text-sm {MUTED}")
            limits = (
                ("Budget", request.budget, "₹"), ("Maximum changes", request.max_changes, ""),
                ("Minimum transfer", request.min_transfer, "min"), ("Maximum duration", request.max_duration, "h"),
            )
            for label, value, unit in limits:
                if value is not None:
                    ui.label(f"{label} · {value:g} {unit}").classes(f"text-sm {MUTED}")
        else:
            ui.label("No journey search has been submitted in this session.").classes(f"text-sm {MUTED}")
        ui.label(state.search_message or DEFERRED_MESSAGE).props("role=status").classes("text-sm")
        with ui.row().classes("gap-2"):
            action("Modify search", modify, icon="o_edit")
            if state.preview:
                action("Close demo preview", close_preview)
                action("Open comparison", open_compare, icon="o_compare_arrows")
            else:
                primary_button("Open demo preview", on_click=open_preview)
    if not state.preview:
        return

    notice(DEMO_NOTICE)
    ui.label("Fixed sample corridor · New Delhi to Mumbai · 12–13 February 2030").classes(f"text-sm {MUTED}")
    with surface_card():
        heading("Filter sample journeys")
        with ui.element("div").classes("grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4"):
            order = ui.select(list(SORT_ORDERS), value=SORT_ORDERS[0], label="Sort by").props("outlined")
            budget = ui.number("Maximum sample fare (₹)", min=0).props("outlined")
            changes = ui.select({-1: "Any", 0: "Direct only", 1: "Up to one change"}, label="Maximum changes", value=-1).props("outlined")
            waiting = ui.number("Maximum wait (min)", min=0).props("outlined")

    @ui.refreshable
    def results() -> None:
        matches = select_journeys(
            JOURNEYS.values(), order=order.value, budget=budget.value,
            changes=None if changes.value == -1 else changes.value, max_wait=waiting.value,
        )
        for title, direct in (("Direct routes", True), ("Alternative routes", False)):
            heading(title)
            group = [item for item in matches if (item.changes == 0) == direct]
            if not group:
                empty_state("No matching sample journeys", "Change or clear a filter to see more examples.")
            for item in group:
                journey_card(item, state, on_detail)

    for field in (order, budget, changes, waiting):
        field.on_value_change(lambda: results.refresh())
    results()


def journey_details(state, *, back, open_compare) -> None:
    heading("Journey Details", level=1)
    notice(DEMO_NOTICE)
    action("Back to results", back, icon="o_arrow_back").classes("self-start")
    journey = JOURNEYS.get(state.result_key)
    if journey is None:
        empty_state("No journey selected", "Open a sample journey from the search results.")
        return
    with surface_card():
        heading(route_name(journey))
        ui.label(
            f"{duration(journey.duration)} duration · {journey.changes} changes · "
            f"{duration(journey.waiting)} waiting · Estimated total {fare(journey.fare)}"
        ).classes("font-semibold")
        with ui.row().classes("gap-2"):
            preview_actions(state, journey)
            action("Open comparison", open_compare)

    with surface_card():
        heading("Station timeline and fare breakdown")
        with ui.timeline().props("color=secondary").classes("w-full min-w-0"):
            for index, leg in enumerate(journey.legs):
                with ui.timeline_entry(
                    f"{leg.name} · {leg.number}", subtitle=f"Leg {index + 1}", icon="o_train"
                ):
                    ui.label(f"Board · {DEMO_STATIONS[leg.source]} · {leg.departure:%d %b %Y at %H:%M}")
                    ui.label(f"Arrive · {DEMO_STATIONS[leg.destination]} · {leg.arrival:%d %b %Y at %H:%M}")
                    ui.label(f"Estimated leg fare · {fare(leg.fare)}").classes(f"text-sm {MUTED}")
                if index < journey.changes:
                    wait = journey.transfers[index]
                    with ui.timeline_entry(f"Transfer at {DEMO_STATIONS[leg.destination]}", icon="o_swap_horiz"):
                        ui.label(f"Waiting time · {duration(wait)}")
                        if wait < 30:
                            notice("Short sample transfer. Allow more time when planning a real journey.")


def comparison(state: SessionState, *, open_preview) -> None:
    heading("Compare Routes", level=1)
    notice(DEMO_NOTICE)
    action("Browse demo journeys", open_preview, icon="o_search").classes("self-start")

    @ui.refreshable
    def selected() -> None:
        if not state.comparison:
            empty_state("No journeys selected", "Use Compare Route on a demo result to select up to three journeys.")
            return
        items = [JOURNEYS[key] for key in state.comparison]
        with ui.row().classes("gap-2"):
            for item in items:
                def remove(journey=item) -> None:
                    state.comparison.remove(journey.key)
                    selected.refresh()
                action(f"Remove {route_name(item)}", remove, icon="o_close")
        columns = ["Journey", "Estimated fare", "Duration", "Waiting", "Changes", "Demo score"]
        rows = [
            dict(zip(columns, (route_name(item), fare(item.fare), duration(item.duration),
                               duration(item.waiting), item.changes, f"{item.score}/100")))
            for item in items
        ]
        with surface_card().classes("max-md:hidden overflow-hidden"):
            ui.table(columns=[{"name": name, "label": name, "field": name,
                               "align": "left" if name == "Journey" else "right"} for name in columns],
                     rows=rows, row_key="Journey").classes("w-full min-w-0")
        with ui.column().classes("w-full gap-3 md:hidden"):
            for index, row in enumerate(rows, 1):
                with surface_card():
                    heading(f"{index}. {row['Journey']}")
                    with ui.element("dl").classes("grid grid-cols-[1fr_auto] gap-x-3 gap-y-2 text-sm"):
                        for metric in columns[1:]:
                            described_value(metric, str(row[metric]))
        figure = go.Figure()
        chart_labels = [f"Journey {index}" for index in range(1, len(items) + 1)]
        for name, colour, values in (
            ("Time aboard", INDIGO, [item.duration - item.waiting for item in items]),
            ("Waiting", TURQUOISE, [item.waiting for item in items]),
        ):
            figure.add_bar(
                name=name, x=values, y=chart_labels, orientation="h", marker_color=colour,
                customdata=[route_name(item) for item in items],
                hovertemplate="%{customdata}: %{x} min<extra>%{fullData.name}</extra>",
            )
        figure.update_layout(title="Demo duration in minutes", barmode="stack", template="plotly_dark",
                             margin={"l": 12, "r": 18, "t": 50, "b": 36}, yaxis={"automargin": True},
                             legend={"orientation": "h", "y": -0.22})
        with surface_card():
            ui.plotly(figure).classes("h-80 w-full min-w-0")
            ui.label(" · ".join(f"{i}. {route_name(item)}" for i, item in enumerate(items, 1))).classes(
                f"text-sm {MUTED}"
            )

    selected()
