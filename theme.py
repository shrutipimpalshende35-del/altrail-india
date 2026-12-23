"""Colour palette and typography for the ALTRAIL Signature theme."""

from nicegui import ui
from nicegui.elements.dark_mode import DarkMode

MIDNIGHT_BLUE = "#0A192F"
INDIGO = "#4338CA"
TURQUOISE = "#2DD4BF"
AMBER = "#F59E0B"
CLOUD_WHITE = "#F8FAFC"
DEEP_SLATE = "#0F172A"

WHITE = "#FFFFFF"
LIGHT_BORDER = "#CBD5E1"
DARK_BORDER = "#334155"

FONT_FALLBACKS = '"Segoe UI", system-ui, sans-serif'
HEADING_FONT = f'"Plus Jakarta Sans", {FONT_FALLBACKS}'
BODY_FONT = f'"Inter", {FONT_FALLBACKS}'


def apply_theme(*, dark: bool = False) -> DarkMode:
    """Set up a page and return its controller for switching appearances."""
    ui.colors(
        primary=INDIGO,
        secondary=TURQUOISE,
        info=TURQUOISE,
        warning=AMBER,
        dark=MIDNIGHT_BLUE,
        dark_page=DEEP_SLATE,
    )
    ui.query("body").classes(
        f"bg-[{CLOUD_WHITE}] text-[{DEEP_SLATE}] "
        f"dark:bg-[{DEEP_SLATE}] dark:text-[{CLOUD_WHITE}]"
    ).style(f"font-family: {BODY_FONT}")
    return ui.dark_mode(value=dark)
