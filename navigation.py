"""Navigation names, icons, and active-menu state."""

from collections.abc import Callable
from dataclasses import dataclass

from nicegui import ui

from .theme import TURQUOISE


@dataclass(frozen=True)
class NavigationItem:
    label: str
    icon: str


DASHBOARD = NavigationItem("Dashboard", "o_dashboard")
PLANNER = NavigationItem("Plan Journey", "o_route")
ABOUT = NavigationItem("Help & About", "o_help_outline")
RESULTS = NavigationItem("Search Results", "o_search")
DETAILS = NavigationItem("Journey Details", "o_alt_route")
EXPLORE = NavigationItem("Explore Trains", "o_train")
COMPARE = NavigationItem("Compare Routes", "o_compare_arrows")
SAVED = NavigationItem("Saved Journeys", "o_bookmark_border")
HISTORY = NavigationItem("Search History", "o_history")
ANALYTICS = NavigationItem("Analytics", "o_bar_chart")
SETTINGS = NavigationItem("Settings", "o_settings")
PROFILE = NavigationItem("Guest Profile", "o_account_circle")
LOGIN = NavigationItem("Log in", "o_login")
REGISTER = NavigationItem("Register", "o_person_add")
ADMIN = NavigationItem("Admin Preview", "o_admin_panel_settings")
DESTINATIONS = (
    DASHBOARD, PLANNER, EXPLORE, SAVED, ABOUT,
)


class NavigationHistory:
    def __init__(self):
        self.previous = []

    def visit(self, current, destination):
        if self.previous and self.previous[-1] == destination:
            self.previous.pop()
        elif current != destination:
            self.previous.append(current)

    def back(self):
        return self.previous.pop() if self.previous else DASHBOARD

    def clear(self):
        self.previous.clear()


def build_navigation(on_navigate: Callable[[NavigationItem], None], *, integrated=False) -> Callable[[NavigationItem], None]:
    """Create the menu and keep its active button in sync with navigation."""
    buttons: dict[NavigationItem, ui.button] = {}
    active_style = f"bg-white/12 text-[{TURQUOISE}]"

    def mark_active(destination: NavigationItem) -> None:
        if destination in (RESULTS, DETAILS, COMPARE):
            destination = PLANNER
        for item, button in buttons.items():
            if item == destination:
                button.classes(add=active_style).props("aria-current=page")
            else:
                button.classes(remove=active_style).props(remove="aria-current")

    def callback_for(destination: NavigationItem) -> Callable[[], None]:
        # Give each button its own destination even after the loop finishes.
        return lambda: on_navigate(destination)

    with ui.element("nav").props('aria-label="Main navigation"').classes("flex w-full flex-col gap-1"):
        for item in DESTINATIONS:
            buttons[item] = (
                ui.button(item.label, icon=item.icon, color=None, on_click=callback_for(item))
                .props("flat no-caps align=left")
                .classes(
                    "w-full min-h-11 rounded-xl px-3 text-sm font-medium hover:bg-white/10 "
                    "focus-visible:outline-2 focus-visible:outline-current"
                )
            )
    mark_active(DASHBOARD)
    return mark_active
