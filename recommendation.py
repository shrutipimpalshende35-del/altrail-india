"""Min-max normalize the candidate metrics and apply deterministic ranking."""

import numpy as np

from backend.models import Journey, RoutePreference

WEIGHTS = (0.40, 0.30, 0.15, 0.15)  # Elapsed, fare, waiting, changes.


def rank_journeys(journeys: list[Journey], preference: RoutePreference, *, distance_by_key=None) -> list[dict]:
    unique = list({journey.key: journey for journey in journeys}.values())
    if not unique:
        return []
    values = np.asarray([(j.elapsed, j.fare_paise if j.fare_paise is not None else np.inf, j.waiting, j.changes)
                         for j in unique], dtype=float)
    weights = np.asarray(WEIGHTS)
    if distance_by_key is not None:
        distances = np.asarray([distance_by_key.get(j.key, np.inf) for j in unique])
        values = np.column_stack((values, distances))
        weights = np.append(weights * 0.85, 0.15)
    comparable = np.all(np.isfinite(values), axis=0)
    weights = weights[comparable] / sum(weights[comparable])
    compared = values[:, comparable]
    shifted = compared - compared.min(axis=0)
    ranges = np.ptp(compared, axis=0)
    normalized = np.divide(shifted, ranges, out=np.zeros_like(compared), where=ranges != 0)
    scores = 100 * (1 - normalized @ weights)
    rank_index = {RoutePreference.FASTEST: 0, RoutePreference.CHEAPEST: 1,
                  RoutePreference.WAITING: 2, RoutePreference.CHANGES: 3}
    explanations = {
        RoutePreference.OVERALL: "Weighted balance of elapsed time, estimated fare, waiting and changes.",
        RoutePreference.FASTEST: "Shortest elapsed duration ranks first.",
        RoutePreference.CHEAPEST: "Lowest estimated fare ranks first.",
        RoutePreference.WAITING: "Least transfer waiting ranks first.",
        RoutePreference.CHANGES: "Fewest train changes ranks first.",
    }
    if not comparable[1]:
        explanations[RoutePreference.OVERALL] = "Weighted elapsed time, waiting and changes. Comparable fares are unavailable."
        explanations[RoutePreference.CHEAPEST] = "Known fares sort first. Fare ranking is unavailable for journeys without a fare."
        for choice in (RoutePreference.FASTEST, RoutePreference.WAITING, RoutePreference.CHANGES):
            explanations[choice] += " The recommendation score excludes fare."
    if distance_by_key is not None:
        explanations[preference] += (" Nearby-station distance is included in the score at 15% before missing-value normalization."
                                     if comparable[-1] else " Some ground-distance records are unavailable; distance is omitted from the score.")
        explanations[preference] += " Daytime timing breaks otherwise equal rankings."
    indexes = sorted(range(len(unique)), key=lambda i: (
        values[i, rank_index[preference]] if preference in rank_index else 0,
        -scores[i], *values[i],
        (sum(not 6 <= stamp.hour < 22 for stamp in (unique[i].legs[0].departure, unique[i].legs[-1].arrival))
         if distance_by_key is not None else 0), unique[i].legs[0].departure, unique[i].key,
    ))
    return [{"journey": unique[i], "score": round(float(scores[i]), 2),
             "reason": explanations[preference]} for i in indexes]
