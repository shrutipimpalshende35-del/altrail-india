"""Explore journeys in increasing number of boarded services."""

from collections import deque

from backend.models import Journey
from .validation import MAX_CANDIDATES, MAX_EXPANSIONS, next_legs, reached_destination


def find_journeys(graph, request, *, first_only: bool = False) -> tuple[list[Journey], bool]:
    frontier = deque([()])
    results = []
    discovered = 1
    limited = False
    while frontier:
        path = frontier.popleft()
        if path and reached_destination(graph, request, path[-1].destination):
            results.append(Journey(path))
            if first_only:
                return results, limited
            if len(results) >= MAX_CANDIDATES:
                return results, limited or bool(frontier)
            continue
        if limited:
            continue
        for leg in next_legs(graph, request, path):
            if discovered >= MAX_EXPANSIONS:
                limited = True
                break
            frontier.append((*path, leg))
            discovered += 1
    return results, limited
