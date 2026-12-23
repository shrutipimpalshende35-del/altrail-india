"""Data-backed account, catalogue and analytics panels."""

import numpy as np
import pandas as pd
from nicegui import ui
from plotly import graph_objects as go

from .calculated import NOTICE, money, route_card
from .components import action, empty_state, heading, notice, primary_button, remote_station_filter, surface_card
from .services import ApiError, planner_from_request
from .route_map import route_map
from .state import CLASSES, PREFERENCES
from .theme import TURQUOISE


def remote_panel(loader, render):
    """Provide a loading indicator and keep delayed responses out of closed pages."""
    panel = ui.column().classes("w-full min-w-0")
    with panel:
        ui.label("Loading…").props("role=status")

    async def load():
        try:
            data = await loader()
        except ApiError as error:
            if not panel.is_deleted:
                panel.clear()
                with panel:
                    notice(str(error))
            return
        if not panel.is_deleted:
            panel.clear()
            with panel:
                render(data)

    ui.timer(0.03, load, once=True)


def profile(api, *, logout, identity_changed, open_settings=None, open_history=None,
            open_admin=None, open_analytics=None):
    with surface_card().classes("max-w-2xl"):
        heading("Account Profile", level=1)
        ui.label(f"{api.user['email']} · {api.user['role']}")
        name = ui.input("Display name", value=api.user["name"]).props("outlined maxlength=100")
        status = ui.label().props("role=status")

        async def update():
            try:
                api.user = await api.request("PATCH", "/auth/me", body={"name": name.value})
                identity_changed()
                status.set_text("Profile updated.")
            except ApiError as error:
                status.set_text(str(error))

        with ui.row().classes("gap-2"):
            primary_button("Save profile", on_click=update)
            action("Sign out", logout)
        with ui.row().classes("gap-2"):
            if open_settings:
                action("Settings", open_settings)
            if open_history:
                action("Search History", open_history)
            if api.user["role"] == "admin":
                if open_admin:
                    action("Railway Administration", open_admin)
                if open_analytics:
                    action("Analytics", open_analytics)


def settings(api, state, theme, *, open_profile):
    heading("Settings", level=1)
    if not api.user:
        with surface_card():
            ui.switch("Use dark appearance").bind_value(theme)
            notice("Sign in to save your travel and appearance preferences.")
            action("Account", open_profile).classes("self-start")
        return

    def form(prefs):
        with surface_card().classes("max-w-2xl"):
            chosen_class = ui.select(CLASSES, value=prefs["travel_class"], label="Preferred travel class").props("outlined")
            chosen_rank = ui.select(PREFERENCES, value=prefs["preference"], label="Default journey preference").props("outlined")
            dark = ui.switch("Use dark appearance", value=theme.value).bind_value(theme)
            status = ui.label().props("role=status")

            async def save():
                try:
                    await api.request("PUT", "/preferences", body={
                        "travel_class": chosen_class.value, "preference": chosen_rank.value, "dark_mode": dark.value,
                    })
                    state.default_class = state.planner.travel_class = chosen_class.value
                    state.default_preference = state.planner.preference = chosen_rank.value
                    status.set_text("Preferences saved to your account.")
                except ApiError as error:
                    status.set_text(str(error))

            primary_button("Save preferences", on_click=save).classes("self-start")
            ui.label("Notification delivery is unavailable in this version.").classes("text-sm")

    remote_panel(lambda: api.request("GET", "/preferences"), form)


def personal_records(api, *, saved, refresh, open_profile, show_detail, repeat_search, station_names, open_planner=None):
    heading("Saved Journeys" if saved else "Search History", level=1)
    if not api.user:
        notice("Sign in to access account records. Guest searches are temporary.")
        action("Account", open_profile).classes("self-start")
        if open_planner:
            action("Plan a journey", open_planner).classes("self-start")
        return
    endpoint = "/saved" if saved else "/history"

    async def remove(path):
        try:
            await api.request("DELETE", path)
            refresh()
        except ApiError as error:
            ui.notify(str(error), type="warning")

    def render(rows):
        if not rows:
            empty_state("No saved journeys" if saved else "No search history", "Use the planner to find journeys.")
            if open_planner:
                action("Plan a journey", open_planner).classes("self-start")
            return
        if not saved:
            confirm_action("Clear search history", "Remove all search history for this account?", lambda: remove(endpoint))
        for item in rows:
            if saved:
                row = item["snapshot"]
                route_card(row, station_names=station_names, show_provenance=True, controls=(
                    ("View Journey", lambda journey=row: show_detail(journey)),
                    ("Remove", confirmation("Remove this saved journey from your account?",
                                            lambda record=item: remove(f"{endpoint}/{record['id']}"))),
                ))
            else:
                query = item["request"]
                with surface_card():
                    heading(f"{query['source']} → {query['destination']}")
                    ui.label(f"{query['journey_date']} · {query['preference']}")
                    ui.label("Imported timetable" if item.get("dataset_mode") == "imported" else "Synthetic timetable")
                    action("Search again", lambda request=query: repeat_search(planner_from_request(request)))

    remote_panel(lambda: api.request("GET", endpoint), render)


def confirmation(message, callback):
    def open_dialog():
        with ui.dialog() as dialog, surface_card().classes("max-w-lg"):
            ui.label(message).classes("font-semibold")

            async def confirm():
                dialog.close()
                await callback()

            with ui.row().classes("gap-2"):
                primary_button("Confirm", on_click=confirm)
                action("Cancel", dialog.close)
        dialog.open()
    return open_dialog


def confirm_action(label, message, callback):
    action(label, confirmation(message, callback)).classes("self-start")


def explore(api):
    heading("Explore Trains", level=1)
    notice(api.dataset.get("dataset_notice", NOTICE))
    weekdays = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    with surface_card():
        keyword = ui.input("Train name or identifier").props("outlined maxlength=120")
        station = ui.select({}, label="Filter by station", with_input=True, clearable=True).props("outlined")

        async def load_stations():
            try:
                rows = await api.stations()
                if not station.is_deleted:
                    station.set_options({row["code"]: f"{row['name']} ({row['code']})" for row in rows})
            except ApiError as error:
                ui.notify(str(error), type="warning")
        if api.imported:
            find = remote_station_filter(station, api, {}, on_error=lambda message: ui.notify(message, type="warning"))

            async def initial_stations():
                await find("", initial=True)
            ui.timer(0.03, initial_stations, once=True)
        else:
            ui.timer(0.03, load_stations, once=True)

    def schedule(data):
        train = data["train"]
        if train.get("category"):
            ui.label(f"Source train category · {train['category']}")
        if train.get("distance_km"):
            ui.label(f"Source route distance · {train['distance_km']:g} km")
        if not train["stops"]:
            reason = train.get("reason")
            empty_state("Schedule unavailable", f"This source train could not be validated for journey planning ({reason}). Confirm its schedule with Indian Railways." if reason else "This train has no stop records in the current dataset.")
            return
        if train.get("schedule_available") is False:
            notice("The source has no verified operating days for this train. Its timetable is shown for reference only.")
        ui.label("Operates: " + (", ".join(weekdays[i] for i in sorted(train["weekdays"])) or "Days unavailable"))
        for stop in train["stops"]:
            arrival = f"{stop['arrival'][:5]} (day +{stop['arrival_day']})" if stop["arrival"] else "—"
            departure = f"{stop['departure'][:5]} (day +{stop['departure_day']})" if stop["departure"] else "—"
            note = " · Boarding and alighting unverified" if api.imported and stop["arrival"] == stop["departure"] else ""
            station = stop.get("station_name", stop["station_code"])
            ui.label(f"{stop['position']}. {station} · Arr {arrival} · Dep {departure}{note}").classes("text-sm")
        if api.imported and train["stops"]:
            route_map([(train["code"], train["stops"])])
        if not data["fares"]:
            ui.label("Fare estimates unavailable.")
        for fare in data["fares"]:
            ui.label(f"{fare['source']} → {fare['destination']} · {fare['travel_class']} · {money(fare['amount_paise'])}").classes("text-sm")

    @ui.refreshable
    def train_list():
        async def query():
            params = {"q": keyword.value.strip()}
            if station.value:
                params["station"] = station.value
            return await api.request("GET", "/trains", params=params)

        def render(data):
            if not data["trains"]:
                empty_state("No trains match", "Try a different train identifier, name, or station.")
            for train in data["trains"]:
                with surface_card():
                    heading(f"{train['name']} · {train['code']}")
                    if train.get("schedule_available") is False:
                        ui.label("No validated operating schedule in the imported snapshot.").classes("text-sm")
                    with ui.expansion("Schedule, classes and estimated fares", icon="o_schedule") as exp:
                        async def load_once(event, code=train["code"], expansion=exp):
                            if event.value and not expansion.default_slot.children:
                                with expansion:
                                    action("Back to train list", lambda: expansion.set_value(False), icon="o_arrow_back")
                                    remote_panel(lambda: api.request("GET", f"/trains/{code}/schedule"), schedule)
                        exp.on_value_change(load_once)
        remote_panel(query, render)

    action("Find trains", train_list.refresh).classes("self-start")
    train_list()


def analytics(api):
    heading("Analytics", level=1)
    if not api.user or api.user["role"] != "admin":
        notice("Application usage analytics are available to administrators.")
        return
    notice("Counts reflect stored account searches in this dataset mode. Fares are shown when recorded.")

    def render(payload):
        with ui.element("div").classes("grid w-full min-w-0 gap-4 lg:grid-cols-2"):
            for key, name in (
                ("dates_utc", "Search frequency (UTC)"), ("sources", "Popular sources"),
                ("destinations", "Popular destinations"), ("preferences", "Journey preferences"),
                ("fare_distribution", "Estimated fare distribution (₹)"),
                ("duration_distribution", "Duration distribution (minutes)"),
                ("transfer_counts", "Transfer count"), ("route_types", "Top direct versus connecting results"),
            ):
                with surface_card():
                    heading(name)
                    frame = pd.DataFrame(payload[key])
                    if frame.empty:
                        empty_state("No data available", "Charts will appear after signed-in searches.")
                        continue
                    if key == "fare_distribution":
                        frame["value"] = np.asarray(frame["value"], dtype=float) / 100
                    if key in ("fare_distribution", "duration_distribution") and len(frame) > 1:
                        counts, edges = np.histogram(frame["value"], bins=min(10, len(frame)), weights=frame["count"])
                        chart = go.Figure(go.Bar(x=(edges[:-1] + edges[1:]) / 2, y=counts,
                                                 width=np.diff(edges), marker_color=TURQUOISE))
                    else:
                        chart = go.Figure(go.Bar(x=frame["value"].astype(str).tolist(), y=frame["count"].tolist(), marker_color=TURQUOISE))
                    chart.update_layout(template="plotly_dark", margin=dict(l=30, r=10, t=12, b=65),
                                        xaxis={"automargin": True}, yaxis_title="Searches")
                    ui.plotly(chart).classes("h-64 w-full min-w-0")
    remote_panel(lambda: api.request("GET", "/admin/analytics"), render)
