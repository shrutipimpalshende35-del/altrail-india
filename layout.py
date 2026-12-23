"""Compose the dashboard shell and keep navigation state within the page."""

from dataclasses import replace
import os

from nicegui import app, ui

from . import navigation as nav
from . import calculated, connected_pages
from .accounts import account_form, guest_profile, saved_journeys, search_history, settings
from .browser_session import SESSIONS
from .admin import admin_preview
from .components import action, navigation_drawer, render_brand, sidebar_toggle, station_label
from .dashboard import dashboard_home, journey_planner
from .insights import analytics, explore_trains, help_and_about
from .journeys import comparison, journey_details, search_results
from .management import administration
from .services import ApiClient, ApiError, DisconnectedSearchService, SearchService, planner_from_request
from .state import PlannerOptions, SessionState
from .theme import DARK_BORDER, DEEP_SLATE, HEADING_FONT, LIGHT_BORDER, WHITE, apply_theme


def render_application(api: ApiClient | None = None) -> None:
    """Render a new dashboard with independent state for each visitor."""
    client = ui.context.client
    theme = apply_theme()
    selected = nav.DASHBOARD
    navigation_history = nav.NavigationHistory()
    state = SessionState()
    search_service: SearchService = DisconnectedSearchService()
    station_names = {}
    live_result = None
    live_detail = None
    live_comparison = []
    search_generation = 0
    live_cohort = None
    result_view = {"kind": "All journeys", "sort": "Recommended"}
    search_in_progress = False
    drawer = navigation_drawer()
    drawer_in_layout = True

    def track_drawer_layout(event) -> None:
        nonlocal drawer_in_layout
        drawer_in_layout = bool(event.args)

    drawer.on("onLayout", track_drawer_layout)

    def navigate(destination: nav.NavigationItem, *, record=True) -> None:
        nonlocal selected
        if api and destination in (nav.ADMIN, nav.ANALYTICS) and not (api.user and api.user.get("role") == "admin"):
            destination = nav.PROFILE
            ui.notify("Administrator access required.", type="warning")
        if selected != destination:
            if record:
                navigation_history.visit(selected, destination)
            selected = destination
            label = destination.label
            if api and destination == nav.PROFILE and api.user:
                label = "Account"
            if api and destination == nav.ADMIN:
                label = "Railway Administration"
            page_title.set_text(label)
            mark_active(destination)
            content.refresh()
            # The clicked control can have been deleted by the refresh.
            with client:
                ui.navigate.to("#main-content")
        if not drawer_in_layout:
            drawer.hide()

    def go_back():
        navigate(navigation_history.back(), record=False)

    with drawer:
        render_brand()
        mark_active = nav.build_navigation(navigate, integrated=api is not None)

    with ui.header().classes(
        f"min-h-16 items-center justify-between gap-1 border-b bg-[{WHITE}] px-2 py-1 text-[{DEEP_SLATE}] "
        f"sm:gap-4 sm:px-5 border-[{LIGHT_BORDER}] dark:border-[{DARK_BORDER}] "
        f"dark:bg-[{DEEP_SLATE}] dark:text-white"
    ):
        with ui.row().classes("min-w-0 flex-1 flex-nowrap items-center gap-1 sm:gap-3"):
            sidebar_toggle(drawer).classes("shrink-0 px-2")
            page_title = ui.label(selected.label).classes(
                "min-w-0 text-sm font-bold leading-tight sm:text-base"
            ).style(f"font-family: {HEADING_FONT}")
        with ui.row().classes("shrink-0 flex-nowrap items-center gap-1 sm:gap-3"):
            ui.switch("Dark mode").props("color=secondary").bind_value(theme).classes("text-xs sm:text-sm")
            with ui.button(color=None, on_click=lambda: navigate(nav.PROFILE)).mark("account-control").props(
                "flat no-caps aria-label=Guest"
            ).classes("min-h-11 min-w-11 rounded-xl px-1 text-xs sm:px-2") as account_button:
                ui.icon("o_account_circle", size="20px").props("aria-hidden=true")
                account_name = ui.label("Guest").classes("ml-1 max-w-32 truncate max-sm:hidden")

    def identity_changed():
        user = api.user
        account_name.set_text(user["name"] if user else "Guest")
        account_button.props(f"aria-label={'Account' if user else 'Guest'}")
        if selected == nav.PROFILE:
            page_title.set_text("Account" if user else nav.PROFILE.label)

    def use_timetable_filters(options):
        if api and api.timetable_only:
            options.travel_class = "Any class"
        return options

    def clear_private():
        nonlocal live_result, live_detail, search_generation
        search_generation += 1
        navigation_history.clear()
        live_result = live_detail = None
        state.history.clear()
        live_comparison.clear()
        state.default_class = "Any class"
        state.default_preference = "Best overall"
        state.planner = PlannerOptions()
        identity_changed()
        if selected in (nav.ADMIN, nav.ANALYTICS):
            navigate(nav.PROFILE)
        else:
            content.refresh()

    async def load_preferences():
        try:
            preferences = await api.request("GET", "/preferences")
        except ApiError as error:
            ui.notify(str(error), type="warning")
        else:
            state.default_class = state.planner.travel_class = preferences["travel_class"]
            use_timetable_filters(state.planner)
            state.default_preference = state.planner.preference = preferences["preference"]
            theme.set_value(preferences["dark_mode"])

    async def on_login():
        previous_planner = replace(state.planner)
        clear_private()
        state.planner = previous_planner
        await load_preferences()
        navigate(nav.PROFILE)

    async def logout():
        try:
            await api.logout()
        except ApiError as error:
            ui.notify(str(error), type="warning")
        clear_private()
        theme.set_value(False)

    async def run_search() -> None:
        nonlocal live_result, search_generation, live_cohort, search_in_progress
        if search_in_progress:
            return
        search_in_progress = True
        requested = use_timetable_filters(replace(state.planner))
        try:
            if api:
                search_generation += 1
                generation = search_generation
                result = await api.search(requested)
                if generation != search_generation:
                    return
                live_result = result
                live_cohort = object()
                result_view.clear()
                result_view.update(kind="All journeys", sort="Recommended")
            else:
                state.search_message = await search_service.submit(requested)
        finally:
            search_in_progress = False
        state.history.insert(0, requested)
        state.preview = False
        if selected == nav.RESULTS:
            content.refresh()
        else:
            navigate(nav.RESULTS)

    def show_preview(enabled: bool = True) -> None:
        state.preview = enabled
        if selected == nav.RESULTS:
            content.refresh()
        else:
            navigate(nav.RESULTS)

    def show_details(journey_key: str) -> None:
        state.result_key = journey_key
        state.preview = True
        navigate(nav.DETAILS)

    def show_live_detail(row, history_id=None, cohort=None):
        nonlocal live_detail
        state.preview = False
        live_detail = (row, history_id, cohort)
        navigate(nav.DETAILS)

    def add_compare(row, cohort):
        if any(item["key"] == row["key"] for item, _ in live_comparison):
            ui.notify("This journey is already selected.", type="info")
        elif len(live_comparison) >= 3:
            ui.notify("Compare up to three journeys. Remove a selection first.", type="warning")
        else:
            live_comparison.append((row, cohort))
            ui.notify("Journey added to comparison.", type="positive")

    def remove_compare(key):
        live_comparison[:] = [(row, cohort) for row, cohort in live_comparison if row["key"] != key]

    def live_controls(row, history_id, cohort):
        async def save_row():
            await calculated.save(api, history_id, row["key"])
        save_action = ("Save Journey", save_row) if api.user else ("Sign in to save", lambda: navigate(nav.LOGIN))
        return (("Compare Route", lambda: add_compare(row, cohort)), save_action)

    def live_result_card(row, labels):
        history_id = live_result["history_id"]
        cohort = live_cohort
        calculated.route_card(row, station_names=station_names, labels=labels, controls=(
            ("View Journey", lambda: show_live_detail(row, history_id, cohort)),
            *live_controls(row, history_id, cohort),
        ))

    def show_calculated():
        state.preview = False
        if selected == nav.RESULTS:
            content.refresh()
        else:
            navigate(nav.RESULTS)

    def repeat_search(options: PlannerOptions) -> None:
        state.planner = use_timetable_filters(options)
        navigate(nav.PLANNER)

    def choose_date(request: dict, day: str) -> None:
        repeat_search(planner_from_request({**request, "journey_date": day}))

    async def retry_timetable(request: dict) -> None:
        state.planner = planner_from_request({**request, "travel_class": "Any class", "budget_paise": None})
        try:
            await run_search()
        except ApiError as error:
            ui.notify(str(error), type="warning")

    async def retry_search():
        if live_result:
            state.planner = planner_from_request(live_result["request"])
        try:
            await run_search()
        except ApiError as error:
            ui.notify(str(error), type="warning")

    async def try_verified_journey():
        try:
            example = await api.request("GET", "/journeys/example")
            station_names.update({row["code"]: station_label(row) for row in example["stations"]})
            state.planner = replace(planner_from_request(example["request"]),
                                    automatic_alternatives=state.planner.automatic_alternatives,
                                    source_city=state.planner.source_city,
                                    destination_city=state.planner.destination_city,
                                    nearby_alternatives=state.planner.nearby_alternatives)
            await run_search()
        except ApiError as error:
            ui.notify(str(error), type="warning")

    def plan_saved(journey) -> None:
        repeat_search(PlannerOptions(
            source=journey.legs[0].source, destination=journey.legs[-1].destination,
            travel_class=state.default_class, preference=state.default_preference,
        ))

    def reset_planner(*, filters_only=False) -> None:
        current = state.planner
        state.planner = use_timetable_filters(PlannerOptions(
            source=current.source if filters_only else None,
            destination=current.destination if filters_only else None,
            journey_date=current.journey_date if filters_only else "",
            travel_class="Any class" if filters_only else state.default_class,
            preference="Best overall" if filters_only else state.default_preference,
        ))
        content.refresh()

    @ui.refreshable
    def content() -> None:
        if selected != nav.DASHBOARD:
            with ui.row().classes("w-full items-center gap-2"):
                action("Back", go_back, icon="o_arrow_back")
                with ui.row().props('aria-label="Breadcrumb"').classes("items-center gap-1 text-sm"):
                    action("Home", lambda: navigate(nav.DASHBOARD))
                    if navigation_history.previous and navigation_history.previous[-1] != nav.DASHBOARD:
                        ui.label("› " + navigation_history.previous[-1].label)
                    ui.label("› " + selected.label)
        pages = {
            nav.DASHBOARD: lambda: dashboard_home(
                state.planner, state.history, on_search=run_search,
                shortcuts=() if api else (
                    ("Open demo preview", "o_visibility", show_preview),
                    ("Explore trains", "o_train", lambda: navigate(nav.EXPLORE)),
                ),
                on_history=(lambda: navigate(nav.HISTORY)) if not api or api.user else None,
                api=api, station_names=station_names,
            ),
            nav.PLANNER: lambda: journey_planner(
                state.planner, standalone=True, on_search=run_search, on_reset=reset_planner,
                api=api, station_names=station_names,
            ),
            nav.RESULTS: lambda: search_results(
                state, modify=lambda: navigate(nav.PLANNER), open_preview=show_preview,
                close_preview=lambda: show_preview(False), on_detail=show_details, open_compare=lambda: navigate(nav.COMPARE),
            ),
            nav.DETAILS: lambda: journey_details(state, back=show_preview, open_compare=lambda: navigate(nav.COMPARE)),
            nav.EXPLORE: explore_trains,
            nav.COMPARE: lambda: comparison(state, open_preview=show_preview),
            nav.SAVED: lambda: saved_journeys(state, open_preview=show_preview, on_detail=show_details, on_plan=plan_saved),
            nav.HISTORY: lambda: search_history(state, open_planner=lambda: navigate(nav.PLANNER), on_repeat=repeat_search),
            nav.ANALYTICS: lambda: analytics(state),
            nav.SETTINGS: lambda: settings(state, theme, open_profile=lambda: navigate(nav.PROFILE)),
            nav.PROFILE: lambda: guest_profile(state, open_login=lambda: navigate(nav.LOGIN), open_register=lambda: navigate(nav.REGISTER),
                                               open_settings=lambda: navigate(nav.SETTINGS), open_history=lambda: navigate(nav.HISTORY),
                                               open_analytics=lambda: navigate(nav.ANALYTICS), open_admin=lambda: navigate(nav.ADMIN)),
            nav.LOGIN: lambda: account_form(register=False, switch_form=lambda: navigate(nav.REGISTER)),
            nav.REGISTER: lambda: account_form(register=True, switch_form=lambda: navigate(nav.LOGIN)),
            nav.ADMIN: lambda: admin_preview(state),
            nav.ABOUT: lambda: help_and_about(open_preview=show_preview),
        }
        if api:
            if not state.preview:
                pages.update({
                    nav.RESULTS: lambda: calculated.results(live_result, modify=lambda: navigate(nav.PLANNER),
                                                            open_preview=show_preview, card=live_result_card,
                                                            choose_date=choose_date, retry_timetable=retry_timetable,
                                                            imported=api.imported, try_example=try_verified_journey,
                                                            retry_search=retry_search, view=result_view,
                                                            open_compare=lambda: navigate(nav.COMPARE)),
                    nav.DETAILS: lambda: calculated.details(
                        live_detail[0] if live_detail else None, station_names=station_names,
                        back=go_back, controls=live_controls(*live_detail) if live_detail else (), api=api,
                        variant_controls=(lambda row: live_controls(row, live_detail[1], live_detail[2])) if live_detail else None,
                    ),
                    nav.COMPARE: lambda: calculated.comparison(live_comparison, remove=remove_compare,
                                                              open_results=show_calculated,
                                                              open_preview=show_preview, refresh=content.refresh,
                                                              default_notice=api.dataset.get("dataset_notice")),
                })
            else:
                pages[nav.RESULTS] = lambda: search_results(
                    state, modify=lambda: navigate(nav.PLANNER), open_preview=show_preview,
                    close_preview=show_calculated, on_detail=show_details, open_compare=lambda: navigate(nav.COMPARE),
                )
            pages.update({
                nav.ABOUT: lambda: help_and_about(integrated=True, api=api, open_preview=show_preview),
                nav.EXPLORE: lambda: connected_pages.explore(api),
                nav.PROFILE: lambda: connected_pages.profile(api, logout=logout, identity_changed=identity_changed,
                                                                open_settings=lambda: navigate(nav.SETTINGS), open_history=lambda: navigate(nav.HISTORY),
                                                                open_admin=lambda: navigate(nav.ADMIN), open_analytics=lambda: navigate(nav.ANALYTICS))
                if api.user else guest_profile(state, open_login=lambda: navigate(nav.LOGIN),
                                              open_register=lambda: navigate(nav.REGISTER), integrated=True,
                                              open_settings=lambda: navigate(nav.SETTINGS)),
                nav.LOGIN: lambda: account_form(register=False, switch_form=lambda: navigate(nav.REGISTER), api=api, on_login=on_login),
                nav.REGISTER: lambda: account_form(register=True, switch_form=lambda: navigate(nav.LOGIN), api=api),
                nav.SETTINGS: lambda: connected_pages.settings(api, state, theme, open_profile=lambda: navigate(nav.PROFILE)),
                nav.SAVED: lambda: connected_pages.personal_records(
                    api, saved=True, refresh=content.refresh, open_profile=lambda: navigate(nav.PROFILE),
                    show_detail=show_live_detail, repeat_search=repeat_search, station_names=station_names,
                    open_planner=lambda: navigate(nav.PLANNER),
                ),
                nav.HISTORY: lambda: connected_pages.personal_records(
                    api, saved=False, refresh=content.refresh, open_profile=lambda: navigate(nav.PROFILE),
                    show_detail=show_live_detail, repeat_search=repeat_search, station_names=station_names,
                    open_planner=lambda: navigate(nav.PLANNER),
                ),
                nav.ANALYTICS: lambda: connected_pages.analytics(api),
                nav.ADMIN: lambda: administration(api),
            })
        pages[selected]()
        if api and selected == nav.COMPARE and state.preview:
            def calculated_view():
                state.preview = False
                content.refresh()
            action("Compare calculated journeys", calculated_view).classes("self-start")

    # NiceGUI supplies the outer page container and responsive grid utilities.
    ui.query(".nicegui-content").classes("!p-0")
    with ui.element("main").mark("page-content").props('id=main-content tabindex=-1').classes(
        "mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-5 "
        "sm:px-6 sm:py-7 scroll-mt-20"
    ):
        if api:
            api.on_expired = clear_private
            if api.user:
                identity_changed()
                ui.timer(0.03, load_preferences, once=True)
            status = ui.label("").props("role=status").classes("text-sm text-slate-600 dark:text-slate-300")
            status.set_visibility(False)

            async def health_check():
                try:
                    was_imported = api.imported
                    was_timetable_only = api.timetable_only
                    had_provider = api.dataset.get("live_provider_available", False)
                    health = await api.health()
                    status.set_visibility(False)
                    if (was_imported != api.imported or was_timetable_only != api.timetable_only
                            or had_provider != health.get("live_provider_available", False)):
                        use_timetable_filters(state.planner)
                        content.refresh()
                except ApiError as error:
                    status.set_text(str(error))
                    status.set_visibility(True)
            if "service" not in api.dataset:
                ui.timer(0.03, health_check, once=True)
        content()


async def render_integrated_application() -> None:
    api = ApiClient(browser_id=app.storage.browser["id"], registry=SESSIONS)
    await api.restore()
    if os.environ.get("ALTRAIL_TIMETABLE_MODE") == "imported":
        api.dataset = {"dataset_mode": "imported", "has_verified_fares": False}
    render_application(api)
