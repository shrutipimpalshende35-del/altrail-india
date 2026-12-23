"""Session data and planner validation without UI or persistent storage."""

from dataclasses import dataclass, field, replace
from datetime import date
from math import isfinite

from .demo_data import DEMO_STATIONS

PREFERENCES = ["Best overall", "Fastest route", "Lowest fare", "Minimum train changes", "Minimum waiting time"]
CLASSES = ["Any class", "Sleeper", "AC 3 Tier", "AC 2 Tier", "AC Chair Car"]


@dataclass
class PlannerOptions:
    source: str | None = None
    destination: str | None = None
    journey_date: str = ""
    preference: str = PREFERENCES[0]
    travel_class: str = CLASSES[0]
    budget: float | None = None
    max_changes: float | None = None
    min_transfer: float | None = None
    max_duration: float | None = None
    automatic_alternatives: bool = True
    source_city: bool = True
    destination_city: bool = True
    nearby_alternatives: bool = True
    nearby_radius_km: int = 100
    check_availability: bool = False
    availability_class: str = "Sleeper"
    reservation_quota: str = "GN"


@dataclass
class SessionState:
    planner: PlannerOptions = field(default_factory=PlannerOptions)
    history: list[PlannerOptions] = field(default_factory=list)
    saved: list[str] = field(default_factory=list)
    comparison: list[str] = field(default_factory=list)
    preview: bool = False
    search_message: str = ""
    result_key: str | None = None
    guest_name: str = ""
    guest_email: str = ""
    default_class: str = CLASSES[0]
    default_preference: str = PREFERENCES[0]
    reminders: bool = False
    admin_tables: dict[str, list[dict[str, str]]] = field(default_factory=dict)

    def remember_search(self) -> None:
        self.history.insert(0, replace(self.planner))

    def add_to_comparison(self, key: str) -> str:
        if key in self.comparison:
            return "This journey is already selected."
        if len(self.comparison) >= 3:
            return "Remove a journey before adding another. You can compare up to three."
        self.comparison.append(key)
        return "Journey added to comparison."


def validate_search(options: PlannerOptions, *, today: date | None = None, stations=None) -> str | None:
    allowed = DEMO_STATIONS if stations is None else stations
    if options.source not in allowed or options.destination not in allowed:
        return "Choose a source station and a destination station."
    if options.source == options.destination:
        return "Choose two different stations."
    if not options.journey_date:
        return "Choose a journey date."
    try:
        chosen_date = date.fromisoformat(options.journey_date)
    except ValueError:
        return "Choose a valid journey date."
    if chosen_date < (today or date.today()):
        return "Choose today or a future date."
    limits = (
        (options.budget, 0.01, False, "Maximum budget must be greater than zero."),
        (options.max_changes, 0, True, "Maximum train changes must be a non-negative whole number."),
        (options.min_transfer, 0, True, "Minimum transfer time must be a non-negative whole number."),
        (options.max_duration, 0.01, False, "Maximum journey duration must be greater than zero."),
    )
    for value, minimum, whole_number, message in limits:
        if value is not None and (not isfinite(value) or value < minimum or (whole_number and value % 1)):
            return message
    for value, maximum, message in (
        (options.budget, 1_000_000, "Maximum budget is ₹1,000,000."),
        (options.max_changes, 4, "Maximum train changes is four."),
        (options.min_transfer, 720, "Minimum transfer time cannot exceed 720 minutes."),
        (options.max_duration, 48, "Maximum journey duration cannot exceed 48 hours."),
    ):
        if value is not None and value > maximum:
            return message
    if options.travel_class not in CLASSES or options.preference not in PREFERENCES:
        return "Choose a valid travel class and preference."
    return None
