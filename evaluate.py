"""Run python -m research.evaluate to regenerate the research artifacts."""

from datetime import timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import pandas as pd
import plotly.express as px

from algorithms import bfs, dijkstra
from algorithms.graph import build_graph
from backend.fare_service import fare_options
from backend.journey_service import direct_journeys, result_item, search_graph
from backend.models import Journey, RoutePreference, SearchRequest
from database.db import connect
from database.repositories import read_fares, read_trains
from database.seed import seed

ROOT = Path(__file__).resolve().parents[1]
MONDAY = "2030-02-11"
RUNS = 7
QUERIES = (
    ("Delhi–Mumbai direct", {}, 1, {"max_changes": 0}),
    ("Delhi–Mumbai one transfer", {}, 1, {"max_changes": 1, "budget_paise": 90_000}),
    ("Delhi–Mumbai two transfers", {}, 1, {"budget_paise": 83_000}),
    ("Delhi–Mumbai alternatives", {}, 4, {}),
    ("Delhi–Mumbai cheapest", {}, 4, {"preference": RoutePreference.CHEAPEST}),
    ("Pune–Nagpur overnight", {"source": "PUNE", "destination": "NGP"}, 1, {}),
    ("Vadodara invalid connection", {}, 0, {"max_changes": 1, "budget_paise": 70_000}),
    ("Madgaon unreachable", {"destination": "MAO"}, 0, {}),
)


def reference(graph, request):
    """Exhaustively traverse a small graph using independent acceptance checks."""
    accepted = set()
    rejected_transfers = 0

    def visit(station, legs, seen, rides, spent):
        nonlocal rejected_transfers
        if station == request.destination:
            accepted.add(Journey(legs).key)
            return
        if len(legs) == request.max_changes + 1:
            return
        for edge in graph.outgoing.get(station, ()):
            if edge.destination in seen or edge.service in rides:
                continue
            if not legs and edge.departure.date() != request.journey_date:
                continue
            if legs and edge.departure - legs[-1].arrival < timedelta(minutes=max(20, request.min_transfer_minutes)):
                rejected_transfers += 1
                continue
            started = legs[0].departure if legs else edge.departure
            total = spent + edge.fare_paise
            if edge.arrival - started > timedelta(minutes=request.max_duration_minutes):
                continue
            if request.budget_paise is not None and total > request.budget_paise:
                continue
            visit(edge.destination, (*legs, edge), seen | {edge.destination}, rides | {edge.service}, total)

    visit(request.source, (), {request.source}, set(), 0)
    return accepted, rejected_transfers


def measure(function):
    measurements = []
    result = function()
    for _ in range(RUNS):
        start = perf_counter_ns()
        result = function()
        measurements.append((perf_counter_ns() - start) / 1_000_000)
    return result, median(measurements)


def serialized(journeys):
    return [result_item(journey, 0, "") for journey in journeys if journey]


def run(path):
    rows = []
    for label, stations, expected, limits in QUERIES:
        request = SearchRequest(**({"source": "NDLS", "destination": "CSMT", "journey_date": MONDAY}
                                   | stations | limits))
        with connect(path) as connection:
            graph = build_graph(read_trains(connection), fare_options(read_fares(connection, request.travel_class)), request)
        truth, rejected = reference(graph, request)
        assert len(truth) == expected, (label, len(truth), expected)
        methods = (
            ("Direct baseline", lambda: serialized(direct_journeys(graph, request)[0])),
            ("BFS", lambda: serialized(bfs.find_journeys(graph, request)[0])),
            ("Dijkstra elapsed", lambda: serialized([dijkstra.best_journey(graph, request, criterion="elapsed")[0]])),
            ("Combined ranking", lambda: search_graph(graph, request)["journeys"]),
        )
        for name, function in methods:
            result, milliseconds = measure(function)
            valid = sum(item["key"] in truth for item in result)
            top = result[0] if result else {}
            rows.append({
                "scenario": label, "method": name, "expected_feasible": expected, "returned_routes": len(result),
                "valid_routes": valid, "median_ms": round(milliseconds, 6),
                "reference_rejected_transfer_attempts": rejected,
                "top_services": " → ".join(leg["train_code"] for leg in top.get("legs", [])),
                "top_fare_paise": top.get("fare_paise"), "top_duration_minutes": top.get("duration_minutes"),
                "top_changes": top.get("changes"),
            })
    return pd.DataFrame(rows)


def report(frame):
    lines = [
        "# Synthetic timetable research results", "",
        "Run `.venv\\Scripts\\python.exe -m research.evaluate` from the project folder.",
        "The experiment seeds a fresh temporary SQLite database from the five bundled CSV files: 10 stations, 10 trains, 22 stops, 13 weekday records and 15 fares.",
        "It uses eight deterministic requests, of which six are feasible. The reference performs a separate exhaustive traversal on the small dated graph and checks its counts against independently enumerated expectations.",
        "The graph uses at most 48 elapsed hours per journey, a maximum of four supported changes, and a 20-minute transfer floor. Evaluation requests allow at most two changes.",
        "Each method is warmed up once and timed seven times with `perf_counter_ns`. Timings exclude database reads and graph construction. They include each method’s output construction and are descriptive for this local run.",
        "BFS lists alternatives in boarding order. Dijkstra elapsed returns one minimum-elapsed route in the bounded reference set. Combined returns ranked candidates. Score and timing results are not estimates of real railway operations.",
        "", "| Method | Feasible queries found | Valid routes | Routes returned | Median query time (ms) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, group in frame.groupby("method", sort=False):
        success = ((group["expected_feasible"] > 0) & (group["returned_routes"] > 0)).sum()
        lines.append(f"| {name} | {success}/6 | {group['valid_routes'].sum()} | {group['returned_routes'].sum()} | {group['median_ms'].median():.4f} |")
    lines.extend(["", "## Combined ranking by scenario", "",
                  "| Scenario | Top services | Estimated fare | Elapsed minutes | Changes | Reference transfer rejections |",
                  "| --- | --- | ---: | ---: | ---: | ---: |"])
    for row in frame[frame["method"] == "Combined ranking"].to_dict("records"):
        fare = f"₹{row['top_fare_paise'] / 100:,.2f}" if pd.notna(row["top_fare_paise"]) else "—"
        minutes = int(row["top_duration_minutes"]) if pd.notna(row["top_duration_minutes"]) else "—"
        changes = int(row["top_changes"]) if pd.notna(row["top_changes"]) else "—"
        lines.append(f"| {row['scenario']} | {row['top_services'] or 'No journey'} | {fare} | {minutes} | {changes} | {row['reference_rejected_transfer_attempts']} |")
    lines.extend(["", "Transfer rejection counts are reference traversal attempts, which can revisit the same edge from different paths. The 10-minute Vadodara connection fails validation, and Madgaon is unreachable in this fixture.",
                  "", "The [evaluation CSV](research/evaluation.csv) contains per-query measurements. The [interactive Plotly charts](research/evaluation.html) show runtime and route counts.", ""])
    (ROOT / "RESEARCH_BASELINE.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    with TemporaryDirectory(dir=ROOT / "research") as folder:
        path = Path(folder) / "research.db"
        assert seed(path).accepted == 70
        frame = run(path)
    frame.to_csv(ROOT / "research" / "evaluation.csv", index=False)
    plot = frame.melt(id_vars=["scenario", "method"], value_vars=["median_ms", "returned_routes"],
                      var_name="measure", value_name="value")
    chart = px.bar(plot, x="scenario", y="value", color="method", facet_row="measure", barmode="group",
                   title="ALTRAIL INDIA synthetic timetable evaluation", height=750)
    chart.update_yaxes(matches=None, showticklabels=True)
    chart.write_html(ROOT / "research" / "evaluation.html", div_id="altrail-evaluation", include_plotlyjs=True)
    report(frame)
    print(f"Wrote {len(frame)} measurements, charts and RESEARCH_RESULTS.md.")


if __name__ == "__main__":
    main()
