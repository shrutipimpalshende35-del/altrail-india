"""Find minimum elapsed time or fare over full, dated path states."""

from heapq import heappop, heappush
from itertools import count

from backend.models import Journey
from .validation import MAX_EXPANSIONS, next_legs, reached_destination


def best_journey(graph, request, *, criterion: str) -> tuple[Journey | None, bool]:
    if criterion not in ("elapsed", "fare_paise"):
        raise ValueError("Choose elapsed or fare_paise.")
    sequence = count()
    queue = [(0, next(sequence), ())]
    discovered = 1
    limited = False
    while queue:
        _, _, path = heappop(queue)
        if path and reached_destination(graph, request, path[-1].destination):
            return Journey(path), limited
        if limited:
            continue
        for leg in next_legs(graph, request, path):
            if criterion == "fare_paise" and leg.fare_paise is None:
                continue
            if discovered >= MAX_EXPANSIONS:
                limited = True
                break
            extended = Journey((*path, leg))
            heappush(queue, (getattr(extended, criterion), next(sequence), extended.legs))
            discovered += 1
    return None, limited
