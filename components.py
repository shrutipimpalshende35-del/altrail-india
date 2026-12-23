"""Shared NiceGUI components for future dashboard pages."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from nicegui import ui
from nicegui.elements.drawer import LeftDrawer
from nicegui.elements.mixins.text_element import TextElement
from nicegui.events import ClickEventArguments, Handler

from .theme import (
    CLOUD_WHITE,
    DARK_BORDER,
    DEEP_SLATE,
    HEADING_FONT,
    INDIGO,
    LIGHT_BORDER,
    MIDNIGHT_BLUE,
    TURQUOISE,
    WHITE,
)

MUTED = "text-slate-600 dark:text-slate-300"


def action(text: str, on_click: Callable[[], None], *, icon: str | None = None) -> ui.button:
    return ui.button(text, icon=icon, on_click=on_click, color=None).props("outline no-caps").classes(
        "min-h-11 rounded-xl px-3 focus-visible:outline-2 focus-visible:outline-current"
    )


def station_label(row):
    label = f"{row['name']} ({row['code']})"
    if row.get("city"):
        label += f" · {row['city']}"
    if row.get("state"):
        label += f" · {row['state']}"
    if row.get("has_services") is not None and not row["has_services"]:
        label += " · No imported passenger schedules"
    return label


def remote_station_filter(field, api, known, *, on_error):
    """Query the catalogue after typing and ignore superseded replies."""
    from .services import ApiError

    sequence = 0
    field.props("input-debounce=250")

    async def find(query, *, initial=False):
        nonlocal sequence
        if initial and sequence:
            return
        sequence += 1
        generation = sequence
        try:
            rows = await api.station_matches(query)
        except ApiError as error:
            if generation == sequence and not field.is_deleted:
                on_error(str(error))
            return
        if generation != sequence or field.is_deleted:
            return
        matches = {row["code"]: station_label(row) for row in rows}
        known.update(matches)
        if field.value in known:
            matches[field.value] = known[field.value]
        field.set_options(matches)

    async def typed(event):
        await find(event.args if isinstance(event.args, str) else "")

    field.on("input-value", typed)
    return find


def notice(text: str) -> None:
    ui.label(text).classes(
        "w-full rounded-xl bg-amber-50 p-3 text-sm leading-relaxed text-amber-950 "
        "dark:bg-amber-950 dark:text-amber-100"
    )


def empty_state(title: str, message: str) -> None:
    with ui.column().classes("w-full items-center gap-2 rounded-xl border border-dashed border-slate-400/60 p-6 text-center"):
        ui.icon("o_inbox", size="27px").props("aria-hidden=true").classes(MUTED)
        ui.label(title).classes("font-semibold")
        ui.label(message).classes(f"text-sm {MUTED}")


def described_value(label: str, value: str) -> None:
    TextElement(tag="dt", text=label).classes(MUTED)
    TextElement(tag="dd", text=value).classes("m-0 text-right font-semibold")


def approved_logo(directory: Path) -> Path | None:
    """Use only an explicitly named individual approved logo; ignore boards."""
    for name in ("logo-on-dark.svg", "logo-on-dark.png", "logo.svg", "logo.png", "logo.webp"):
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def render_brand() -> None:
    directory = Path(__file__).resolve().parents[1] / "assets" / "branding"
    logo = approved_logo(directory)
    with ui.row().classes("mb-7 w-full flex-nowrap items-center gap-3 px-1 pt-2"):
        if logo:
            ui.image(logo).props('fit=contain alt="ALTRAIL INDIA"').classes("h-12 w-48")
        else:
            with ui.element("div").classes(
                f"grid size-10 shrink-0 place-items-center rounded-xl bg-[{TURQUOISE}] text-[{DEEP_SLATE}]"
            ).props("aria-hidden=true"):
                ui.icon("o_train", size="24px")
            ui.label("ALTRAIL INDIA").classes("text-base font-extrabold tracking-wide").style(
                f"font-family: {HEADING_FONT}"
            )


def heading(text: str, *, level: Literal[1, 2] = 2) -> TextElement:
    """Create a semantic page title or section heading."""
    size = "text-2xl sm:text-3xl" if level == 1 else "text-xl sm:text-2xl"
    return (
        TextElement(tag=f"h{level}", text=text)
        .classes(f"m-0 font-bold {size}")
        .style(f"font-family: {HEADING_FONT}")
    )


def surface_card() -> ui.card:
    """Create a card that can hold child components in a with block."""
    return ui.card(align_items="stretch").classes(
        "w-full min-w-0 gap-4 rounded-2xl border p-4 shadow-sm sm:p-6 "
        f"border-[{LIGHT_BORDER}] bg-[{WHITE}] "
        f"dark:border-[{DARK_BORDER}] dark:bg-[{MIDNIGHT_BLUE}] dark:shadow-none"
    )


def primary_button(
    text: str, *, on_click: Handler[ClickEventArguments]
) -> ui.button:
    """Create an Indigo action button with a caller-supplied click handler."""
    return (
        ui.button(text, on_click=on_click, color="primary")
        .props("no-caps unelevated text-color=white")
        .classes(
            "min-h-11 rounded-xl px-4 font-semibold "
            "focus-visible:outline-2 focus-visible:outline-offset-2 "
            f"focus-visible:outline-[{INDIGO}] dark:focus-visible:outline-[{TURQUOISE}]"
        )
    )


def navigation_drawer() -> LeftDrawer:
    """Create a top-level sidebar that adapts to the layout width."""
    return (
        ui.left_drawer()
        .props("width=272")
        .classes(f"p-4 bg-[{MIDNIGHT_BLUE}] text-[{CLOUD_WHITE}]")
    )


def sidebar_toggle(drawer: LeftDrawer) -> ui.button:
    """Create a labeled control that opens and closes the sidebar."""
    button = (
        ui.button("Menu", icon="o_menu", on_click=drawer.toggle, color=None)
        .props(f"flat no-caps aria-controls=ng-{drawer.id}")
        .classes(
            "min-h-11 rounded-xl "
            "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-current"
        )
    )

    def update_expanded() -> None:
        if drawer.value is not None:
            button.props(f"aria-expanded={str(drawer.value).lower()}")

    drawer.on_value_change(update_expanded)
    update_expanded()
    return button
