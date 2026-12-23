import asyncio

import pytest
from nicegui import ui
from nicegui.testing import user_simulation

from frontend import components, theme


def luminance(hex_colour: str) -> float:
    """Calculate relative luminance from the three sRGB channels."""
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    red, green, blue = linear
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


@pytest.mark.parametrize(
    "foreground,background",
    [
        (theme.DEEP_SLATE, theme.CLOUD_WHITE),
        (theme.DEEP_SLATE, theme.WHITE),
        (theme.CLOUD_WHITE, theme.MIDNIGHT_BLUE),
        (theme.CLOUD_WHITE, theme.DEEP_SLATE),
        (theme.WHITE, theme.INDIGO),
        (theme.DEEP_SLATE, theme.TURQUOISE),
        (theme.DEEP_SLATE, theme.AMBER),
    ],
)
def test_text_colour_pairs_have_sufficient_contrast(foreground, background):
    darker, lighter = sorted((luminance(foreground), luminance(background)))
    assert (lighter + 0.05) / (darker + 0.05) >= 4.5


def test_components_compose_and_toggle_in_nicegui():
    async def exercise_page():
        drawer = mode = menu = None

        def test_page():
            nonlocal drawer, mode, menu
            mode = theme.apply_theme()
            drawer = components.navigation_drawer()
            with drawer:
                ui.label("Navigation")
            with ui.header():
                menu = components.sidebar_toggle(drawer)
            with components.surface_card():
                components.heading("Appearance", level=1)
                components.primary_button("Change theme", on_click=mode.toggle)

        async with user_simulation(test_page) as user:
            await user.open("/")
            assert mode is not None and mode.value is False
            assert drawer is not None and menu is not None
            await user.should_see("Appearance")

            user.find("Change theme").click()
            assert mode.value is True
            user.find("Change theme").click()
            assert mode.value is False

            drawer.hide()
            assert menu.props["aria-expanded"] == "false"
            user.find("Menu").click()
            assert drawer.value is True
            assert menu.props["aria-expanded"] == "true"
            user.find("Menu").click()
            assert drawer.value is False

    asyncio.run(exercise_page())
