"""Measure the local imported timetable independently of synthetic benchmarks."""

import json
import platform
from statistics import median
from time import perf_counter
import tracemalloc

from backend.journey_service import imported_search
from backend.models import SearchRequest
from database.db import connect
from database.railway_import import TIMETABLE_DB

QUERIES = (
    ("PUNE", "CSMT", 0), ("PUNE", "CSMT", 2), ("MMCT", "NDLS", 2),
    ("CSMT", "NZM", 2), ("PUNE", "NGP", 2), ("MAS", "SBC", 2),
)


def measure(request):
    start = perf_counter()
    metrics = {}
    with connect(TIMETABLE_DB, readonly=True) as connection:
        result = imported_search(connection, request, include_empty_details=True, measurements=metrics)
    metrics["total_seconds"] = perf_counter() - start
    return result, metrics


def main():
    print(platform.platform(), platform.python_version(), platform.processor())
    with connect(TIMETABLE_DB, readonly=True) as connection:
        print("integrity:", connection.execute("PRAGMA integrity_check").fetchone()[0],
              "foreign key violations:", len(connection.execute("PRAGMA foreign_key_check").fetchall()))
    for source, destination, changes in QUERIES:
        query = SearchRequest(source=source, destination=destination, journey_date="2026-12-17", max_changes=changes)
        measure(query)
        runs = [measure(query) for _ in range(3)]
        result, metrics = runs[0]
        tracemalloc.start()
        try:
            measure(query)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        best = next(iter(result["journeys"]), {})
        print(json.dumps({
            "source": source, "destination": destination, "max_changes": changes,
            "candidates": result["candidate_count"], "returned": len(result["journeys"]),
            "truncated": result["truncated"], "top_train_numbers": [leg["train_code"] for leg in best.get("legs", [])],
            "departure": best.get("legs", [{}])[0].get("departure"),
            "arrival": best.get("legs", [{}])[-1].get("arrival"),
            "median_query_ms": round(median(item["total_seconds"] for _, item in runs) * 1000, 1),
            "median_graph_ms": round(median(item["graph_seconds"] for _, item in runs) * 1000, 1),
            "python_peak_mib": round(peak / 2**20, 2), **{key: metrics[key] for key in ("indexed_stations", "legs")},
        }), flush=True)


if __name__ == "__main__":
    main()
