"""Account forms and session-local guest views."""

from dataclasses import replace
import re

from nicegui import ui

from .components import MUTED, action, empty_state, heading, notice, primary_button, render_brand, surface_card
from .demo_data import DEMO_NOTICE, DEMO_STATIONS, JOURNEYS
from .journeys import journey_card, route_name
from .state import CLASSES, PREFERENCES
from .services import ApiError

ACCOUNT_NOTICE = "Authentication and account creation require the future backend. Use sample inputs for this form preview."


def valid_email(email: str) -> bool:
    return re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email.strip()) is not None


def validate_registration(name: str, email: str, password: str, confirmation: str, acknowledged: bool,
                          minimum=6) -> str | None:
    if not name.strip():
        return "Enter your name."
    if not valid_email(email):
        return "Enter a valid email address."
    if len(password) < minimum:
        return f"Password must contain at least {minimum} characters."
    if len(password) > 128:
        return "Password must contain no more than 128 characters."
    if len(confirmation) > 128:
        return "Confirm password must contain no more than 128 characters."
    if password != confirmation:
        return "The passwords must match."
    if not acknowledged:
        return "Acknowledge the demonstration terms to continue."
    return None


def account_form(*, register: bool, switch_form, api=None, on_login=None) -> None:
    title = "Register" if register else "Log in"
    with surface_card().classes("mx-auto max-w-xl"):
        if api:
            with ui.column().classes("rounded-xl bg-[#0A192F] px-4 text-white"):
                render_brand()
        heading(title, level=1)
        minimum = api.dataset.get("password_min_length", 6) if api else 6
        notice("Local academic application." if api else ACCOUNT_NOTICE)
        if register:
            name = ui.input("Name").props("outlined autocomplete=off")
        email = ui.input("Email").props("outlined type=email autocomplete=off")
        password = ui.input("Password", password=True, password_toggle_button=True).props(
            'outlined autocomplete="new-password"' if register else 'outlined autocomplete="current-password"'
        )
        if register:
            ui.label(f"Password must contain at least {minimum} characters.").classes("text-xs")
            confirm = ui.input("Confirm password", password=True, password_toggle_button=True).props(
                'outlined autocomplete="new-password"'
            )
            for field in (name, email, password, confirm):
                field.on_value_change(lambda _, current=field: setattr(current, "error", None))
            terms = ui.checkbox("I understand timetable data and live service availability have limitations." if api
                                else "I acknowledge these forms are an academic demonstration.")
        status = ui.label().props("role=status").classes("text-sm font-semibold")
        submitting = False

        async def submit() -> None:
            nonlocal submitting
            if submitting:
                return
            status.set_text("")
            if register:
                error = validate_registration(name.value, email.value, password.value, confirm.value, terms.value, minimum)
            else:
                error = None
                if not valid_email(email.value):
                    error = "Enter a valid email address."
                elif not password.value:
                    error = "Enter a password."
            if error:
                status.set_text(error)
                if register:
                    field = (name if "name" in error.lower() else email if "email" in error.lower()
                             else confirm if "match" in error.lower() or error.startswith("Confirm password")
                             else password if "password" in error.lower() else None)
                    if field is not None:
                        field.error = error
                ui.notify(error, type="warning")
                return
            secret = password.value
            confirmation = confirm.value if register else None
            if api:
                submitting = True
                submit_button.props("loading")
                try:
                    if register:
                        await api.request("POST", "/auth/register", body={
                            "name": name.value.strip(), "email": email.value.strip(), "password": secret,
                            "confirm_password": confirmation,
                        })
                        password.set_value("")
                        confirm.set_value("")
                        ui.notify("Account created. You can now sign in.", type="positive")
                        switch_form()
                    else:
                        await api.login(email.value.strip(), secret)
                        password.set_value("")
                        await on_login()
                except ApiError as failure:
                    if register and failure.status == 409:
                        message = "An account already uses that email address. Sign in or use another email."
                        email.error = message
                    else:
                        message = str(failure)
                    status.set_text(message)
                finally:
                    submitting = False
                    submit_button.props(remove="loading")
                return
            status.set_text("Form checks passed. Account services are unavailable in this frontend preview.")
            ui.notify("Form checks passed. No account action was performed.", type="info")

        with ui.row().classes("gap-2"):
            button_text = ("Create account" if register else "Sign in") if api else (
                "Validate registration" if register else "Validate login"
            )
            submit_button = primary_button(button_text, on_click=submit)
            action("Go to login" if register else "Go to registration", switch_form)


def guest_profile(state, *, open_login, open_register, integrated=False, open_settings=None, open_history=None,
                  open_analytics=None, open_admin=None) -> None:
    with surface_card().classes("max-w-2xl"):
        heading("Guest Profile", level=1)
        if integrated:
            notice("You are browsing as a guest. Sign in to save and manage your journeys.")
            with ui.row().classes("gap-2"):
                action("Log in", open_login)
                action("Register", open_register)
                if open_settings:
                    action("Settings", open_settings)
            return
        notice("Guest session. Profile changes are temporary. Account storage is pending.")
        name = ui.input("Name", value=state.guest_name).props("outlined")
        email = ui.input("Email", value=state.guest_email).props("outlined type=email")
        status = ui.label().props("role=status").classes("text-sm")

        def save() -> None:
            if email.value and not valid_email(email.value):
                status.set_text("Enter a valid email address or leave it blank.")
                ui.notify("Check the email address.", type="warning")
                return
            state.guest_name, state.guest_email = name.value.strip(), email.value.strip()
            status.set_text("Guest profile updated for this session.")
            ui.notify("Guest profile updated for this session.", type="positive")

        with ui.row().classes("gap-2"):
            primary_button("Save guest profile", on_click=save)
            action("Log in", open_login)
            action("Register", open_register)
            for label, callback in (("Settings", open_settings), ("Search History", open_history),
                                    ("Analytics", open_analytics), ("Admin Preview", open_admin)):
                if callback:
                    action(label, callback)


def settings(state, theme, *, open_profile) -> None:
    with surface_card().classes("max-w-2xl"):
        heading("Settings", level=1)
        ui.label("Appearance and planner preferences work for this session. Account sync and notification delivery require the backend.").classes(f"text-sm {MUTED}")
        ui.switch("Use dark appearance").props("color=secondary").bind_value(theme)
        ui.select(CLASSES, label="Preferred travel class").props("outlined").bind_value(state, "default_class")
        ui.select(PREFERENCES, label="Default journey preference").props("outlined").bind_value(
            state, "default_preference"
        )
        ui.checkbox("Journey reminders preference (session only)").bind_value(state, "reminders")

        def apply_defaults() -> None:
            state.planner.travel_class = state.default_class
            state.planner.preference = state.default_preference
            ui.notify("Preferences applied to your planner.", type="positive")

        with ui.row().classes("gap-2"):
            primary_button("Apply to planner", on_click=apply_defaults)
            action("Edit guest profile", open_profile)


def saved_journeys(state, *, open_preview, on_detail, on_plan) -> None:
    heading("Saved Journeys", level=1)
    notice(DEMO_NOTICE + " Saved items are temporary for this session.")
    with ui.row().classes("w-full items-center gap-2"):
        query = ui.input("Search saved journeys").props("outlined clearable").classes("min-w-0 grow")
        kind = ui.select(["All journeys", "Direct", "Connecting"], value="All journeys",
                         label="Route type").props("outlined")
        action("Browse demo journeys", open_preview)

    @ui.refreshable
    def items() -> None:
        term = (query.value or "").strip().lower()
        matches = [
            JOURNEYS[key] for key in state.saved
            if term in f"{route_name(JOURNEYS[key])} {JOURNEYS[key].legs[0].number}".lower()
            and (kind.value == "All journeys" or (kind.value == "Direct") == (JOURNEYS[key].changes == 0))
        ]
        if not matches:
            empty_state("No saved journeys", "Save a demo journey from the results or clear your filters.")
        for item in matches:
            def remove(journey=item) -> None:
                state.saved.remove(journey.key)
                items.refresh()
            journey_card(item, state, on_detail, on_remove=remove)
            action("Search again", lambda journey=item: on_plan(journey)).classes("self-start")

    query.on_value_change(lambda: items.refresh())
    kind.on_value_change(lambda: items.refresh())
    items()


def search_history(state, *, open_planner, on_repeat) -> None:
    heading("Search History", level=1)
    ui.label("Search attempts are available for this session. The route service is disconnected.").classes(
        f"text-sm {MUTED}"
    )
    with ui.row().classes("w-full items-center gap-2"):
        query = ui.input("Search history by station").props("outlined clearable").classes("min-w-0 grow")
        preference = ui.select(["All preferences", *PREFERENCES], value="All preferences",
                               label="Filter by preference").props("outlined")
        action("Open planner", open_planner)

    @ui.refreshable
    def items() -> None:
        term = (query.value or "").strip().lower()
        matches = [
            (index, item) for index, item in enumerate(state.history)
            if term in f"{DEMO_STATIONS[item.source]} {DEMO_STATIONS[item.destination]}".lower()
            and preference.value in ("All preferences", item.preference)
        ]
        if not matches:
            empty_state("No search history", "Submit a journey request or clear your filters.")
        for index, request in matches:
            def remove(position=index) -> None:
                state.history.pop(position)
                items.refresh()
            with surface_card():
                heading(f"{DEMO_STATIONS[request.source]} → {DEMO_STATIONS[request.destination]}")
                ui.label(f"{request.journey_date} · {request.travel_class} · {request.preference}").classes(
                    f"text-sm {MUTED}"
                )
                with ui.row().classes("gap-2"):
                    action("Search again", lambda original=request: on_repeat(replace(original)))
                    action("Remove", remove, icon="o_delete_outline")

    query.on_value_change(lambda: items.refresh())
    preference.on_value_change(lambda: items.refresh())
    items()
