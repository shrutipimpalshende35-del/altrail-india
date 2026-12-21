# ALTRAIL INDIA final synthetic evaluation

Run `.venv\Scripts\python.exe -m research.release_evaluation`. The [original baseline](RESEARCH_BASELINE.md) and its CSV and charts remain separate.

## Experimental setup

Both datasets were seeded in fresh temporary SQLite databases. Feasibility counts were specified from the timetable design before running a separate exhaustive reference traversal. Reference enumeration reuses the validated dated leg graph while independently checks connecting edges, repeated stops, budget and duration. The four methods and API use the same queries within each dataset.

| Dataset | Stations | Trains | Stops | Weekday rows | Fares | Queries | Feasible | Infeasible |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 10 | 10 | 22 | 13 | 15 | 8 | 6 | 2 |
| Expanded | 50 | 100 | 257 | 103 | 415 | 43 | 26 | 17 |

Environment: Python 3.13.17, SQLite 3.50.4, FastAPI 0.168.0, Pandas 3.1.2, NumPy 2.5.5, Plotly 7.2.0. Host: Windows AMD64, 12 logical CPUs.

One warm-up and 9 timed repetitions per method and query used `perf_counter_ns`. P95 pools repetitions across queries for each dataset and method. Core timings use a prebuilt graph, include result construction and exclude database reads, graph construction and HTTP. FastAPI response timing uses in-process ASGI HTTP, including request validation, database reads, graph construction, ranking, response serialization and client JSON decoding. It excludes TCP, browser rendering and login. Kernel timings and API timings describe different scopes.

Each request respects the 48-hour elapsed horizon, a 20-minute transfer floor, and at most four supported changes. Requests exercise limits from zero through four. Results cover only these synthetic cases.

## Results

| Dataset | Method | Solved feasible | Valid / returned | Oracle routes | Median ms | Mean ms | P95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | Direct only | 4/6 | 4/4 | 12 | 0.0272 | 0.0298 | 0.0524 |
| Baseline | BFS | 6/6 | 12/12 | 12 | 0.0935 | 0.1074 | 0.2121 |
| Baseline | Dijkstra elapsed | 6/6 | 6/6 | 12 | 0.1168 | 0.1038 | 0.1423 |
| Baseline | Combined | 6/6 | 12/12 | 12 | 0.7732 | 1.3770 | 3.6122 |
| Baseline | FastAPI response | 6/6 | 12/12 | 12 | 13.8465 | 15.7765 | 29.1259 |
| Expanded | Direct only | 19/26 | 69/69 | 82 | 0.0179 | 0.0705 | 0.2861 |
| Expanded | BFS | 26/26 | 82/82 | 82 | 0.0529 | 0.1077 | 0.3098 |
| Expanded | Dijkstra elapsed | 26/26 | 26/26 | 82 | 0.0661 | 0.0980 | 0.2161 |
| Expanded | Combined | 26/26 | 82/82 | 82 | 0.5724 | 1.1382 | 4.6449 |
| Expanded | FastAPI response | 26/26 | 82/82 | 82 | 21.6237 | 24.1173 | 38.7410 |

## Comparable route differences

- Baseline: 4 matched queries with valid top routes for both methods. Combined minus direct median fare ₹+0.00 and median elapsed time +0 min. Observed differences ranged from ₹-800.00 to ₹+0.00 and +0 to +50 min.
- Expanded: 19 matched queries with valid top routes for both methods. Combined minus direct median fare ₹+0.00 and median elapsed time +0 min. Observed differences ranged from ₹-800.00 to ₹+0.00 and +0 to +50 min.

The CSV records per-query top fare, duration and changes, coverage, and transfer rejections. Coverage divides valid unique returned routes by the exhaustive reference count. The rejection column counts transfer attempts observed by the independent reference, including candidates departing too early. Counts can include the same connection explored from different prefixes.

The baseline reproduces Delhi–Mumbai direct, one-change and two-change outcomes and Pune–Nagpur overnight. The expanded Monday corridors require three changes. A departure ten minutes after arrival fails the transfer floor.

[Final measurements](research/final_evaluation.csv) · [Plotly comparison charts](research/final_evaluation.html)
# Nationwide progressive-search addendum

The historical research content in this guide is preserved. The separately dated [verified nationwide evaluation](research/nationwide_evaluation_verified_20261219.json) uses the version-5 imported database and the automatic nearby-search pipeline. Raw discovered options are retained in groups and variations for evaluation. Its measured results are not live railway information. The [nationwide coverage report](NATIONWIDE_COVERAGE.md) describes geographical coverage, search bounds and the validation methodology.

