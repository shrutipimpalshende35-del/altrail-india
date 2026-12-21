"""Common timetable, budget and duration rules for route traversal."""

from datetime import datetime, time, timedelta

from backend.models import IST, Journey, JourneyLeg, SearchRequest
from .graph import ScheduleGraph

MAX_EXPANSIONS = 50_000
MAX_CANDIDATES = 1_000
STATION_MINIMUM_MINUTES = 20


def reached_destination(graph, request, station):
    return graph.is_destination(station) if hasattr(graph, "is_destination") else station == request.destination


def next_legs(graph: ScheduleGraph, request: SearchRequest, path: tuple[JourneyLeg, ...]):
    if len(path) > request.max_changes:
        return
    first_day = datetime.combine(request.journey_date, time.min, IST)
    station = path[-1].destination if path else request.source
    earliest = (path[-1].arrival + timedelta(minutes=max(STATION_MINIMUM_MINUTES, request.min_transfer_minutes))
                if path else first_day)
    visited = {path[0].source, *(leg.destination for leg in path)} if path else set()
    used_services = {leg.service for leg in path}
    budget = request.budget_paise
    allow_unknown = getattr(graph, "allow_unknown_fares", False)
    if budget is not None:
        if not allow_unknown and any(leg.fare_paise is None for leg in path):
            return
        budget -= sum(leg.fare_paise for leg in path if leg.fare_paise is not None)
    if not path and hasattr(graph, "starting_options"):
        options = graph.starting_options(earliest, request.max_changes + 1)
    elif hasattr(graph, "boarding_options"):
        options = graph.boarding_options(station, earliest, request.max_changes + 1 - len(path))
    else:
        options = graph.from_station(station, earliest)
    for leg in options:
        if not path and leg.departure.date() > request.journey_date:
            break
        if path and leg.departure >= path[0].departure + timedelta(minutes=request.max_duration_minutes):
            break
        duration = leg.arrival - (path[0].departure if path else leg.departure)
        if (leg.destination in visited or leg.destination == leg.source or leg.service in used_services
                or duration > timedelta(minutes=request.max_duration_minutes)):
            continue
        if budget is not None:
            if leg.fare_paise is None and not allow_unknown or leg.fare_paise is not None and leg.fare_paise > budget:
                continue
        yield leg


def valid_journey(graph: ScheduleGraph, request: SearchRequest, journey: Journey) -> bool:
    """Replay each leg against the dated graph and the request's constraints."""
    if not journey.legs or not reached_destination(graph, request, journey.legs[-1].destination):
        return False
    path = ()
    for leg in journey.legs:
        if leg not in next_legs(graph, request, path):
            return False
        path = (*path, leg)
    return True
