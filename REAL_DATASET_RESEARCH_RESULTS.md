# Imported timetable research results

## Alternative search verification

The same version-4 snapshot contains 8,958 stations, 3,819 trains, 207,857 stop records and 24,873 service-day entries. There were no foreign-key violations. The search fix keeps weekly service dates, forward passenger stops, the minimum transfer time and the total journey-duration constraint.

Before the fix, PUNE to NGP with two train changes allowed took 18.73 seconds in one local run, exceeding the 12-second frontend HTTP timeout. PUNE to CSMT took 17.40 seconds. The SQL previously applied the row limit before excluding stops that could not reach the destination in the allowed number of rides. It also included a separate row per operating weekday. The revised graph filters reachable destinations in SQLite, fetches one weekly bitmask per train stop pair, and builds a separate one-change search before the larger bounded search. The frontend allows 40 seconds for journey search requests.

On the same device and date, one observed run after the algorithm change took 5.46 seconds for PUNE to NGP and 5.46 seconds for PUNE to CSMT. These are single local observations, not a latency guarantee. Searches with two transfers allowed for the major pairs still reported bounds. The historical result page retained a connecting option among the first 50 displayed. The current passenger recommendation policy groups identical ordered train combinations and initially displays up to 10 distinct direct and 10 distinct connecting recommendations. The historical raw measurements below are preserved.

### Direct journey checks

All rows below use 19 December 2026, Any class, no fare limit, a maximum of zero changes, a 48-hour duration limit, and fastest route preference. The direct search did not reach a cap in any row. Times are source snapshot values in IST.

| Origin → destination | Train | Departure | Arrival | Direct results |
| --- | --- | --- | --- | ---: |
| PUNE → NGP | 12113 | 19 Dec 17:40 | 20 Dec 09:25 | 1 |
| PUNE → CSMT | 12128 | 19 Dec 17:55 | 19 Dec 21:00 | 17 |
| CSMT → PUNE | 12127 | 19 Dec 06:45 | 19 Dec 09:52 | 16 |
| PUNE → HYB | 12701 | 19 Dec 01:25 | 19 Dec 12:10 | 2 |
| PUNE → SBC | 16529 | 19 Dec 11:45 | 20 Dec 08:50 | 1 |
| MMCT → NDLS | 12951 | 19 Dec 16:40 | 20 Dec 08:30 | 2 |
| NDLS → MAS | 12622 | 19 Dec 22:30 | 21 Dec 07:15 | 3 |
| NGP → CSMT | 12290 | 19 Dec 20:50 | 20 Dec 07:50 | 2 |

### Connection-only check

On 19 December 2026, PUNE to AJNI has no direct journey. With one change allowed, a 25-minute minimum transfer, no budget and a 48-hour limit, both indexed algorithms agreed with the independent raw stop-pair enumeration. The oracle found **169 connecting journeys and zero direct journeys**. BFS returned the identical set and Dijkstra's shortest elapsed duration was 1,200 minutes. The search reported no truncation.

One recommendation uses train 11042 from PUNE at 09:35 to CSMT at 13:45, waits 75 minutes, then takes train 12139 from CSMT at 15:00 to AJNI at 05:35 the next day. No cross-terminal transfer is implied. The first train's service began on 18 December. Reproduce the independent comparison with `.venv\Scripts\python.exe -m research.verify_alternative_search`.

NGPB (Nagpur SE) has zero imported stop rows, while NGP and AJNI have 99 and 73 respectively. With the destination city option enabled for NGP, one-change search from PUNE returned journeys terminating at both NGP and AJNI. City searches expand only the first and final terminals, and changes require the same physical station code. See the [Indian Railways station list](https://indianrailways.gov.in/station_name.pdf#page=9) for the NGP and AJNI entries.

## Search fix verification

The current import accepts same-minute pass-through points while preserving strict chronology between passenger events. The checks below used **19 December 2026, Any class, no budget, zero train changes, a 48-hour limit and Fastest route**. Both BFS and schedule-aware Dijkstra returned direct routes for all six station pairs without a reported search cap. Times are from the imported snapshot in IST.

| Search | Dijkstra result | Departure | Arrival | Direct candidates |
| --- | --- | --- | --- | ---: |
| PUNE → CSMT | `12128` | 19 Dec 17:55 | 19 Dec 21:00 | 17 |
| CSMT → PUNE | `12127` | 19 Dec 06:45 | 19 Dec 09:52 | 16 |
| PUNE → NGP | `12113` | 19 Dec 17:40 | 20 Dec 09:25 | 1 |
| MMCT → NDLS | `12951` | 19 Dec 16:40 | 20 Dec 08:30 | 2 |
| PUNE → SBC | `16529` | 19 Dec 11:45 | 20 Dec 08:50 | 1 |
| NDLS → MAS | `12622` | 19 Dec 22:30 | 21 Dec 07:15 | 3 |

With two changes allowed on 19 December, the planner also found PUNE → DD on `51325`, a 50-minute transfer, then DD → SBC on `16501`. The latter train started its run on 18 December and was boarded at Daund on 19 December. This exercises the difference between the train’s origin date and the passenger’s boarding date.

The measurements and 18 December checks below predate the pass-through validation fix. They document the earlier import and its exclusions.

## Reproduction and method

Run `.venv\Scripts\python.exe -m research.imported_evaluation` from the workspace after importing the pinned snapshot. The earlier synthetic benchmarks remain in [RESEARCH_RESULTS.md](RESEARCH_RESULTS.md).

The six configurations below used Thursday, 17 December 2026, Any class, no budget, a 25-minute minimum transfer and a 48-hour duration limit. A warm-up precedes three timed runs per case. Measurements came from Windows 11 with Python 3.13.17 and an Intel64 Family 6 Model 186 CPU. The query time includes SQLite access, schedule indexing, ranking and result assembly. HTTP, browser rendering and concurrency are outside this measurement. Graph time measures reverse reachability and loading dated ride options during the main search. The memory figures come from a separate run with Python `tracemalloc` and exclude SQLite native allocations.

| Source → destination | Max changes | Ranked / returned | Limit hit | Median query | Median graph | Python peak |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| PUNE → CSMT | 0 | 14 / 14 | No | 9.6 ms | 5.0 ms | 0.08 MiB |
| PUNE → CSMT | 2 | 1,000 / 50 | Yes | 5,695.8 ms | 3,522.3 ms | 25.20 MiB |
| MMCT → NDLS | 2 | 0 / 0 | No | 1,064.4 ms | 1,055.3 ms | 1.67 MiB |
| CSMT → NZM | 2 | 1,000 / 50 | Yes | 5,885.4 ms | 3,800.1 ms | 28.88 MiB |
| PUNE → NGP | 2 | 1,000 / 50 | Yes | 4,337.0 ms | 2,816.7 ms | 21.72 MiB |
| MAS → SBC | 2 | 1,000 / 50 | Yes | 2,099.1 ms | 1,598.1 ms | 13.55 MiB |

The timetable graph fetches dated rides by boarding station through the station and stop-order indexes. A reverse query finds stations that can reach the destination within the remaining number of rides. In the sampled connecting queries, the engine materialized full boarding lists at 4–100 stations out of 8,958 imported stations. Exact destination lookups are cached separately. Searches are bounded by 100 full boarding lists, 12,000 undated join rows per lookup, 80,000 loaded dated rides, the path search’s 50,000-state cap, and the 1,000-candidate cap per traversal. The historical API returned the first 50 ranked journeys; current grouping keeps every discovered raw option within those bounds for research, independent of the passenger display cap. Alternate date suggestions in imported mode are bounded to direct journeys over the next seven days. These are measurements for one snapshot and a small query set.

## Route checks and official comparison

| Route | Imported snapshot result |
| --- | --- |
| Pune → Mumbai CSMT | Direct `12128` leads the ranked list on the test date, 17:55–21:00 IST. `12124` failed validation in this snapshot. |
| Mumbai Central → New Delhi | No feasible candidate under the test settings. Train `12951` failed chronology validation. Mumbai CSMT → Hazrat Nizamuddin returned a direct `12137` candidate with overnight arrival. |
| Pune → Nagpur | The snapshot contains overnight direct trains `12113` and `12135` on the test date, 17:40–09:25. |
| Chennai Central → Bengaluru | The leading bounded result connected `12623` and `16322` and arrived the next morning. |

The official 2026 index confirms the Pune–Mumbai endpoints of `12127/12128` and the Deccan Queen, and the Pune–Nagpur endpoints of `12113/12114` and `12135/12136`. The official Rajdhani table lists `12951` departing Mumbai Central at 17:00 and reaching New Delhi at 08:32 the next day. The raw snapshot shows 16:40 and 08:30 and fails chronology validation. That disagreement demonstrates why the dashboard labels the source as an imported snapshot. [Train number index](https://rb.indianrailways.gov.in/uploads/directorate/coaching/TAG_2026/TableNumberIndex.pdf#page=2) · [Official Rajdhani timetable](https://rb.indianrailways.gov.in/uploads/directorate/coaching/TAG_2026/3.pdf#page=9)

The public NTES route enquiry could not be verified in the test environment. The comparison above uses the Railway Board’s published annual tables. It does not establish a specific run’s operational status.

## V2 station-pair verification

These checks used 18 December 2026 in the imported snapshot, with Any class, no budget, a 25-minute transfer minimum, up to two train changes and a 48-hour duration cap. Station codes identify the tested terminals for each city. Four-digit times below are IST. The expected rows are timetable candidates and carry no live status.

| Requested pair | Station codes | Observed candidate |
| --- | --- | --- |
| Pune → Mumbai | PUNE → CSMT | Direct `12128`, 17:55–21:00 |
| Mumbai → Pune | CSMT → PUNE | Direct `12123`, 17:10–20:25 |
| Pune → Nagpur | PUNE → NGP | Direct `12113`, 17:40–09:25 next day |
| Mumbai → Delhi | CSMT → NDLS | Direct `12137`, 19:40–21:15 next day |
| Delhi → Mumbai | NDLS → CSMT | Direct `12138`, 05:20–07:35 next day |
| Pune → Hyderabad | PUNE → HYB | Direct `17031`, 16:35–05:55 next day |
| Mumbai → Bengaluru | CSMT → SBC | Direct `16529`, 08:05–08:50 next day |
| Delhi → Chennai | NDLS → MAS | No candidate on 18 or 19 December under these constraints. Tests from NZM also returned no candidate. |
| Pune → Bengaluru | PUNE → SBC | Direct `16529`, 11:45–08:50 next day |
| Nagpur → Hyderabad | NGP → HYB | Connection `12140` → `17031`, 21:00–05:55 on 20 December |

For Mumbai–Delhi, the selected Mumbai terminus matters. `MMCT` → `NDLS` had no candidate on either day. The CSMT pairing did. For Delhi–Chennai, the search was not truncated. It found boarding options from NDLS but no complete journey within the configured limits and imported coverage.

SQLite's query plan used the composite train-and-station index for an exact stop lookup. The timetable database passed `integrity_check` and had zero foreign-key violations after the V2 migration.
