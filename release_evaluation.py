"""Generate final research evidence from isolated baseline and expanded databases."""

import asyncio
from importlib.metadata import version
import json
import os
import platform
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import httpx2
import numpy as np
import pandas as pd
import plotly.express as px

from algorithms import bfs, dijkstra
from algorithms.graph import build_graph
from backend.api import create_app
from backend.fare_service import fare_options
from backend.journey_service import direct_journeys, search_graph
from backend.models import SearchRequest
from database.db import connect
from database.repositories import read_fares, read_trains
from database.seed import seed
from .evaluate import MONDAY, QUERIES, ROOT, reference
from .expanded_dataset import REGIONS, seed_expanded, station_code

REPEATS = 9
ALGORITHM_NAMES = ("Direct only", "BFS", "Dijkstra elapsed", "Combined")
API_NAME = "FastAPI response"


def cases(expanded=False):
    for label, stations, count, limits in QUERIES:
        yield label, count, SearchRequest(**(
            {"source": "NDLS", "destination": "CSMT", "journey_date": MONDAY} | stations | limits
        ))
    if not expanded:
        return
    for i, name in enumerate(REGIONS, 1):
        prefix = f"{name} synthetic"
        rules = (
            ("three changes", 1, 1, 5, MONDAY, {"max_changes": 3}),
            ("short connection rejected", 0, 1, 5, MONDAY, {"max_changes": 2}),
            ("budget constrained", 0, 1, 5, MONDAY, {"max_changes": 4, "budget_paise": 79_999}),
            ("Wednesday direct", 1, 1, 5, "2030-02-13", {"max_changes": 0}),
            ("overnight Friday", 1, 6, 7, "2030-02-15", {"max_changes": 0}),
            ("Tuesday alternatives", 11, 6, 8, "2030-02-12", {"max_changes": 0}),
        )
        for label, count, start, end, day, options in rules:
            yield f"{prefix} {label}", count, SearchRequest(source=station_code(i, start),
                destination=station_code(i, end), journey_date=day, **options)
        yield f"{prefix} unreachable region", 0, SearchRequest(
            source=station_code(i, 1), destination=station_code(i % len(REGIONS) + 1, 5), journey_date=MONDAY,
        )


def summarize_journey(journey):
    return {
        "key": journey.key, "fare_paise": journey.fare_paise, "duration_minutes": journey.elapsed,
        "changes": journey.changes, "legs": [{"train_code": leg.train_code} for leg in journey.legs],
    }


def algorithm_calls(graph, query):
    def routes(kernel):
        items, limited = kernel(graph, query)
        return [summarize_journey(journey) for journey in items], limited

    def elapsed():
        journey, limited = dijkstra.best_journey(graph, query, criterion="elapsed")
        return [summarize_journey(journey)] if journey else [], limited

    def combined():
        result = search_graph(graph, query)
        return result["journeys"], result["truncated"] or result["has_more_results"]

    return (
        (ALGORITHM_NAMES[0], lambda: routes(direct_journeys)),
        (ALGORITHM_NAMES[1], lambda: routes(bfs.find_journeys)),
        (ALGORITHM_NAMES[2], elapsed),
        (ALGORITHM_NAMES[3], combined),
    )


def record(dataset, name, method, truth, rejected, rows, limited, samples):
    top = rows[0] if rows and rows[0]["key"] in truth else {}
    valid = len(truth.intersection(row["key"] for row in rows))
    return {
        "dataset": dataset, "scenario": name, "method": method, "expected_routes": len(truth),
        "returned_routes": len(rows), "valid_routes": valid, "coverage": valid / len(truth) if truth else None,
        "limited": limited, "reference_rejected_transfer_attempts": rejected,
        "median_ms": round(float(np.median(samples)), 6), "mean_ms": round(float(np.mean(samples)), 6),
        "samples_ms": json.dumps(samples),
        "top_services": " → ".join(leg["train_code"] for leg in top.get("legs", [])),
        "top_fare_paise": top.get("fare_paise"), "top_duration_minutes": top.get("duration_minutes"),
        "top_changes": top.get("changes"),
    }


async def dataset_rows(path, *, expanded):
    dataset = "Expanded" if expanded else "Baseline"
    measurements = []
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=create_app(path)),
                                 base_url="http://local-evaluation") as client:
        for label, expected, query in cases(expanded):
            with connect(path) as connection:
                graph = build_graph(read_trains(connection), fare_options(read_fares(connection, query.travel_class)), query)
            truth, rejected = reference(graph, query)
            if graph.truncated or len(truth) != expected:
                raise AssertionError((label, len(truth), expected))
            for method, run in algorithm_calls(graph, query):
                run()
                samples = []
                for _ in range(REPEATS):
                    start = perf_counter_ns()
                    rows, limited = run()
                    samples.append(round((perf_counter_ns() - start) / 1_000_000, 6))
                measurements.append(record(dataset, label, method, truth, rejected, rows, limited, samples))

            request = query.model_dump(mode="json")
            (await client.post("/journeys/search", json=request)).raise_for_status()
            samples = []
            for _ in range(REPEATS):
                start = perf_counter_ns()
                response = await client.post("/journeys/search", json=request)
                response.raise_for_status()
                result = response.json()
                samples.append(round((perf_counter_ns() - start) / 1_000_000, 6))
            raw_rows = [row for group in result["journeys"] for row in (group, *group.get("transfer_variations", []))]
            measurements.append(record(dataset, label, API_NAME, truth, rejected, raw_rows,
                                       result["truncated"], samples))
    return measurements


def summarize(frame):
    rows = []
    for (dataset, method), group in frame.groupby(["dataset", "method"], sort=False):
        feasible = group[group["expected_routes"] > 0]
        values = [value for samples in group["samples_ms"] for value in json.loads(samples)]
        rows.append({
            "Dataset": dataset, "Method": method, "Solved": int((feasible["valid_routes"] > 0).sum()),
            "Feasible": len(feasible), "Valid": int(group["valid_routes"].sum()),
            "Returned": int(group["returned_routes"].sum()), "Oracle routes": int(group["expected_routes"].sum()),
            "Median ms": float(np.median(values)), "Mean ms": float(np.mean(values)),
            "P95 ms": float(np.percentile(values, 95)),
        })
    return pd.DataFrame(rows)


def report(frame, summary, counts):
    lines = [
        "# ALTRAIL INDIA final synthetic evaluation", "",
        "Run `.venv\\Scripts\\python.exe -m research.release_evaluation`. The [original baseline](RESEARCH_BASELINE.md) and its CSV and charts remain separate.",
        "", "## Experimental setup", "",
        "Both datasets were seeded in fresh temporary SQLite databases. Feasibility counts were specified from the timetable design before running a separate exhaustive reference traversal. Reference enumeration reuses the validated dated leg graph while independently checks connecting edges, repeated stops, budget and duration. The four methods and API use the same queries within each dataset.",
        "", "| Dataset | Stations | Trains | Stops | Weekday rows | Fares | Queries | Feasible | Infeasible |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, totals in counts.items():
        queries = frame[(frame["dataset"] == name) & (frame["method"] == API_NAME)]
        feasible = int((queries["expected_routes"] > 0).sum())
        lines.append(f"| {name} | {' | '.join(map(str, totals))} | {len(queries)} | {feasible} | {len(queries)-feasible} |")
    lines.extend([
        "", f"Environment: Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}, "
        f"FastAPI {version('fastapi')}, Pandas {pd.__version__}, NumPy {np.__version__}, Plotly {version('plotly')}. "
        f"Host: {platform.system()} {platform.machine()}, {os.cpu_count()} logical CPUs.",
        "", f"One warm-up and {REPEATS} timed repetitions per method and query used `perf_counter_ns`. "
        "P95 pools repetitions across queries for each dataset and method. Core timings use a prebuilt graph, include result construction and exclude database reads, graph construction and HTTP. "
        "FastAPI response timing uses in-process ASGI HTTP, including request validation, database reads, graph construction, ranking, response serialization and client JSON decoding. It excludes TCP, browser rendering and login. Kernel timings and API timings describe different scopes.",
        "", "Each request respects the 48-hour elapsed horizon, a 20-minute transfer floor, and at most four supported changes. Requests exercise limits from zero through four. Results cover only these synthetic cases.",
        "", "## Results", "", "| Dataset | Method | Solved feasible | Valid / returned | Oracle routes | Median ms | Mean ms | P95 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in summary.to_dict("records"):
        lines.append(f"| {row['Dataset']} | {row['Method']} | {row['Solved']}/{row['Feasible']} | {row['Valid']}/{row['Returned']} | "
                     f"{row['Oracle routes']} | {row['Median ms']:.4f} | {row['Mean ms']:.4f} | {row['P95 ms']:.4f} |")
    lines.extend(["", "## Comparable route differences", ""])
    for name in counts:
        core = frame[(frame["dataset"] == name) & (frame["method"] == "Combined")]
        direct = frame[(frame["dataset"] == name) & (frame["method"] == "Direct only")]
        pairs = core.merge(direct, on="scenario", suffixes=("_combined", "_direct"))
        pairs = pairs.dropna(subset=["top_fare_paise_combined", "top_fare_paise_direct"])
        fare = (pairs["top_fare_paise_combined"] - pairs["top_fare_paise_direct"]) / 100
        elapsed = pairs["top_duration_minutes_combined"] - pairs["top_duration_minutes_direct"]
        lines.append(f"- {name}: {len(pairs)} matched queries with valid top routes for both methods. "
                     f"Combined minus direct median fare ₹{fare.median():+.2f} and median elapsed time {elapsed.median():+g} min. "
                     f"Observed differences ranged from ₹{fare.min():+.2f} to ₹{fare.max():+.2f} and {elapsed.min():+g} to {elapsed.max():+g} min.")
    lines.extend([
        "", "The CSV records per-query top fare, duration and changes, coverage, and transfer rejections. Coverage divides valid unique returned routes by the exhaustive reference count. The rejection column counts transfer attempts observed by the independent reference, including candidates departing too early. Counts can include the same connection explored from different prefixes.", "",
        "The baseline reproduces Delhi–Mumbai direct, one-change and two-change outcomes and Pune–Nagpur overnight. The expanded Monday corridors require three changes. A departure ten minutes after arrival fails the transfer floor.", "",
        "[Final measurements](research/final_evaluation.csv) · [Plotly comparison charts](research/final_evaluation.html)", "",
    ])
    (ROOT / "RESEARCH_RESULTS.md").write_text("\n".join(lines), encoding="utf-8")


async def main():
    rows, counts = [], {}
    with TemporaryDirectory(dir=ROOT / "research") as folder:
        for name, initializer in (("Baseline", seed), ("Expanded", seed_expanded)):
            path = ROOT / folder / f"{name}.db"
            assert not initializer(path).errors
            with connect(path) as connection:
                counts[name] = [connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                                for table in ("stations", "trains", "train_stops", "service_days", "fares")]
            rows.extend(await dataset_rows(path, expanded=name == "Expanded"))
    frame = pd.DataFrame(rows)
    assert (frame["valid_routes"] == frame["returned_routes"]).all()
    assert not frame["limited"].any()
    summary = summarize(frame)
    report(frame, summary, counts)
    frame.to_csv(ROOT / "research/final_evaluation.csv", index=False)
    metrics = summary.melt(id_vars=["Dataset", "Method"], value_vars=["Median ms", "P95 ms", "Solved", "Valid"],
                           var_name="Measure", value_name="Value")
    chart = px.bar(metrics, x="Method", y="Value", color="Dataset", facet_col="Measure",
                   facet_col_wrap=2, barmode="group", title="ALTRAIL INDIA synthetic evaluation", height=810)
    chart.update_yaxes(matches=None, showticklabels=True)
    chart.write_html(ROOT / "research/final_evaluation.html", include_plotlyjs=True, div_id="altrail-release-evaluation")
    print(summary.round(4).to_string(index=False))


if __name__ == "__main__":
    asyncio.run(main())
