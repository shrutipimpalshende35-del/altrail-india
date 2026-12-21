# Synthetic timetable research results

Run `.venv\Scripts\python.exe -m research.evaluate` from the project folder.
The experiment seeds a fresh temporary SQLite database from the five bundled CSV files: 10 stations, 10 trains, 22 stops, 13 weekday records and 15 fares.
It uses eight deterministic requests, of which six are feasible. The reference performs a separate exhaustive traversal on the small dated graph and checks its counts against independently enumerated expectations.
The graph uses at most 48 elapsed hours per journey, a maximum of four supported changes, and a 20-minute transfer floor. Evaluation requests allow at most two changes.
Each method is warmed up once and timed seven times with `perf_counter_ns`. Timings exclude database reads and graph construction. They include each method’s output construction and are descriptive for this local run.
BFS lists alternatives in boarding order. Dijkstra elapsed returns one minimum-elapsed route in the bounded reference set. Combined returns ranked candidates. Score and timing results are not estimates of real railway operations.

| Method | Feasible queries found | Valid routes | Routes returned | Median query time (ms) |
| --- | ---: | ---: | ---: | ---: |
| Direct baseline | 4/6 | 4 | 4 | 0.1173 |
| BFS | 6/6 | 12 | 12 | 0.3097 |
| Dijkstra elapsed | 6/6 | 6 | 6 | 0.2571 |
| Combined ranking | 6/6 | 12 | 12 | 0.7339 |

## Combined ranking by scenario

| Scenario | Top services | Estimated fare | Elapsed minutes | Changes | Reference transfer rejections |
| --- | --- | ---: | ---: | ---: | ---: |
| Delhi–Mumbai direct | SYN01 | ₹1,620.00 | 720 | 0 | 0 |
| Delhi–Mumbai one transfer | SYN02 → SYN03 | ₹850.00 | 810 | 1 | 1 |
| Delhi–Mumbai two transfers | SYN02 → SYN05 → SYN06 | ₹820.00 | 770 | 2 | 1 |
| Delhi–Mumbai alternatives | SYN01 | ₹1,620.00 | 720 | 0 | 4 |
| Delhi–Mumbai cheapest | SYN02 → SYN05 → SYN06 | ₹820.00 | 770 | 2 | 4 |
| Pune–Nagpur overnight | SYN07 | ₹540.00 | 450 | 0 | 0 |
| Vadodara invalid connection | No journey | — | — | — | 1 |
| Madgaon unreachable | No journey | — | — | — | 7 |

Transfer rejection counts are reference traversal attempts, which can revisit the same edge from different paths. The 10-minute Vadodara connection fails validation, and Madgaon is unreachable in this fixture.

The [evaluation CSV](research/evaluation.csv) contains per-query measurements. The [interactive Plotly charts](research/evaluation.html) show runtime and route counts.
