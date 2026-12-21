"""Run reproducible timetable examples against the local database."""

from database.db import DATABASE, connect
from .journey_service import DATA_NOTICE, search
from .models import RoutePreference, SearchRequest


def main() -> None:
    print(DATA_NOTICE)
    monday = {"source": "NDLS", "destination": "CSMT", "journey_date": "2030-02-11"}
    examples = (
        ("Direct", {**monday, "max_changes": 0}),
        ("One connection", {**monday, "max_changes": 1, "budget_paise": 90_000}),
        ("Two connections", {**monday, "budget_paise": 83_000}),
        ("Overnight", {"source": "PUNE", "destination": "NGP", "journey_date": "2030-02-11"}),
        ("10-minute connection rejected", {**monday, "budget_paise": 70_000, "max_changes": 1}),
        ("Unreachable", {**monday, "destination": "MAO"}),
        ("Fastest", {**monday, "preference": RoutePreference.FASTEST}),
        ("Cheapest", {**monday, "preference": RoutePreference.CHEAPEST}),
    )
    with connect(DATABASE) as connection:
        for table in ("stations", "trains", "train_stops", "service_days", "fares"):
            print(f"{table}: {connection.execute(f'SELECT count(*) FROM {table}').fetchone()[0]}")
    for label, options in examples:
        result = search(DATABASE, SearchRequest(**options))
        if not result["journeys"]:
            print(f"{label}: 0 feasible journeys")
            continue
        first = result["journeys"][0]
        legs = first["legs"]
        print(f"{label}: {' + '.join(leg['train_code'] for leg in legs)} | "
              f"{legs[0]['departure']} to {legs[-1]['arrival']} | "
              f"{first['duration_minutes']} min, {first['waiting_minutes']} min waiting | "
              f"INR {first['fare_paise'] / 100:.2f} estimated | "
              f"{first['changes']} changes ({result['candidate_count']} feasible)")


if __name__ == "__main__":
    main()
