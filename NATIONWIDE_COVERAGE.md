# Nationwide railway timetable coverage

This report preserves the version-5 nationwide evaluation. See the [version-6 nationwide database upgrade](NATIONWIDE_DATABASE_UPGRADE.md) for the current dataset and new verification results.

## Intelligent nationwide recommendation update

The nationwide passenger planner searches any imported station code. Exact direct and connecting routes take precedence. If enough exact direct choices are unavailable, or a city-terminal search was requested, an automatic fallback examines nearby station candidates progressively at 10, 25, 50 and up to 100 km. Each stage checks a bounded selection of four additional candidates per endpoint. No passenger is assumed to transfer instantaneously between railway terminals. Railway journeys using alternative endpoints explicitly require independent ground travel.

Geographic distances use the Haversine formula over recorded, plausible source coordinates (8,697 stations). Another 268 stations have missing or unusable coordinates. Coordinate provenance is the historical timetable source; no independent coordinate accuracy or road travel time is guaranteed. When coordinates are absent, verified mapped city terminals may be checked, and the selected station is always searched. Unsupported city-wide selections fall back gracefully. Technical source and coverage metadata now appear in Help & About.

Exact station routes retain the existing indexed schedule search, date-aware legs, BFS, Dijkstra and transfer validation. Nearby searches use progressive train-change limits up to the passenger-selected maximum. Results contain three separate categories with up to ten initial recommendations each, and additional distinct recommendations are accessible through Show More. Group identity includes ordered train numbers, service-instance dates, actual endpoints and changes. Raw validated permutations remain available as detailed variations. Search limits remain visible; expansions can stop once enough relevant choices exist.

The evaluation report [nationwide_evaluation_verified_20261219.json](research/nationwide_evaluation_verified_20261219.json) contains measured queries selected from major and programmatically discovered rural stations. The earlier evaluation [nationwide_evaluation_20261219.json](research/nationwide_evaluation_20261219.json) is preserved as a pre-final optimization measurement. All results remain timetable-derived; no live provider credentials are configured.

The final evaluation found feasible journeys in 14 of 16 selected searches (87.5% of this sample, not a network-wide success rate). The two unsolved cases were PUNE → GHY with a two-transfer bound and the unroutable AMLX → PUNE case. The raw set contained 6,698 routes, grouped into 2,414 distinct recommendations including 539 nearby alternatives. Fourteen searches reported bounds or intentionally limited nearby coverage. Median query latency was 2.773 seconds and the slowest query was 24.298 seconds. The evaluation ran while automated tests were also running, so timings are observations, not performance guarantees.

| Route and date (2026) | Previous raw / direct / connecting | New raw / direct / connecting / nearby | Previous seconds | New seconds |
| --- | --- | --- | ---: | ---: |
| SUR → PUNE, 19 Dec | 1,000 / 22 / 250 | 1,199 / 22 / 373 / 60 | 2.892 | 8.792 |
| PUNE → CSMT, 19 Dec | 1,000 / 19 / 294 | 1,000 / 19 / 453 / 0 | 1.928 | 3.532 |
| R → DBRG, 19 Dec | 1 / 0 / 1 | 2 / 0 / 1 / 1 | 0.316 | 3.353 |
| PUNE → DBG, 23 Dec | 38 / 1 / 20 | 39 / 1 / 20 / 1 | 1.123 | 1.802 |

These comparisons use the same historical dates and one-transfer bound. The new search performs additional geographic work where useful, and retains distinct service instances that the old train-number-only grouping combined. Solapur additionally exercised the unsupported-city fallback. Before the final index and early-exit optimization, the no-service AMLX query took 9.264 seconds; the final observation was 1.610 seconds. The no-coordinate ARVI → KBGN route still found its direct train. NGPB → CSMT initially had no exact-station routes but the new search discovered 372 distinct nearby recommendations within the 10 km radius. Raw results and exact measurements are preserved in the separate JSON reports.

## Data source and limits

ALTRAIL INDIA uses the licensed [Indian-Railway-Data](https://github.com/prasenjit-27/Indian-Railway-Data/tree/1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa) community snapshot. Its collection date is unknown. It contains 8,990 raw station records and 5,208 raw train records. It is a historical national timetable source rather than an official live feed.

The [Ministry of Railways open timetable catalogue](https://data.gov.in/catalog/indian-railways-train-time-table) was last updated in 2018 according to the public catalogue listing. No current complete official bulk download was established. The [community GTFS feed](https://mobilitydatabase.org/feeds/gtfs/mdb-2867) lists 10,074 routes, but its source repository has no established redistribution license or guaranteed current service dates. It was not merged. [IRCTC's official enquiry service policy](https://contents.irctc.co.in/en/TIES_Policy.pdf) describes registered access to date-specific train schedules, trains between stations and other enquiry information. A current complete official integration requires authorized data access and provider documentation. No unauthorized API, scraping or invented records were used.

## Expanded import

The active database is `data/railway_timetable_nationwide.db`. The original `data/railway_timetable.db`, user/account database and original JSON files remain preserved. The new database was generated from the unchanged authorized community snapshot using the version-5 validation rules.

| Measurement | Previous import (v4) | Expanded import (v5) |
| --- | ---: | ---: |
| Stations | 8,958 | 8,965 |
| Searchable trains | 3,819 | 4,777 |
| Ordered stop records, including retained pass-through points | 207,857 | 246,164 |
| Operating-day records | 24,873 | 29,993 |
| Overnight trains | 1,075 | 1,712 |
| Excluded source train records | 1,389 | 431 |
| Verified fare/class/calendar exception records | 0 | 0 |

The new import handles seven valid one-character station codes and recovers 822 trains by omitting 117,106 untimed or equal-time non-passenger points only when the retained passenger route passes validation. Existing valid route records are retained. The importer still rejects an inconsistent chronological order, missing passenger events, unknown station codes, mismatched terminals and missing service calendars. Identifiable trains with invalid schedules (361 records) appear in Explore Trains with a reason and no routable schedule, without inventing times or weekdays. Another 70 source records have invalid identifiers or names and are excluded from the catalogue. No live fares, seats or current cancellations are available.

The expanded database contains 7,349 stations with at least one recorded passenger event and operating day. The remaining directory entries may have only non-passenger points or no searchable service. All 3,819 train identifiers in the earlier import remain present, with 958 additional searchable trains. SQLite integrity and foreign-key checks passed.

## Verified nationwide journeys

Exact-station direct searches used Any class, no budget, maximum zero changes and a 48-hour duration horizon. These dates and timings are supported within the historical snapshot, not confirmation of actual operation or availability.

| Origin → destination | Date (2026) | Direct train example | Direct recommendations |
| --- | --- | --- | ---: |
| PUNE → DBG (Pune–Darbhanga) | 23 Dec | 11033 | 1 |
| CSMT → BBS (Mumbai–Bhubaneswar) | 19 Dec | 11019 | 1 |
| G → KOP (Gondia–Kolhapur) | 19 Dec | 11040 | 1 |
| NGP → R (Nagpur–Raipur) | 19 Dec | 12573 | 18 |
| NDLS → MAS (Delhi–Chennai) | 19 Dec | 12622 | 3 |
| DBRG → GHY (Dibrugarh–Guwahati) | 19 Dec | 12235 | 4 |
| JAT → BDTS (Jammu Tawi–Mumbai Bandra) | 19 Dec | 09022 | 2 |
| SBC → MAS (Bengaluru–Chennai) | 19 Dec | 12028 | 8 |
| ERS → TVC (Ernakulam–Thiruvananthapuram) | 19 Dec | 12432 | 15 |

The expanded snapshot now includes a direct PUNE → AJNI journey on 19 December (train 11039), together with 242 distinct connecting journeys and 929 raw feasible journeys. This supersedes the earlier connection-only case for that particular date; the old research observations are preserved in their historical context.

The new independent connection-only check is R → DBRG (Raipur–Dibrugarh) on 19 December with a maximum of one change. Raw enumeration and the search algorithms returned zero direct and one connecting journey without truncation. Train 15611 boards at R at 06:05 on 19 Dec and arrives NJP at 09:15 on 20 Dec. The transfer wait is 170 minutes. Train 12236 departs NJP at 12:05 on 20 Dec and arrives DBRG at 05:45 on 21 Dec. Total elapsed time is 2,860 minutes (47 h 40 min).

The final full automated suite passed **96 tests in 50.65 seconds**, including regression checks for recovery of untimed points and pass-through duplicates, one-letter station codes, and unavailable train catalogue records. The original primary and previous timetable databases remain preserved; the updated services loaded the new timetable. Live endpoint tests confirmed PUNE → DBG and the connection-only R → DBRG search, successful single-character station lookup, and a clear unavailable-schedule explanation for a rejected train. The verified example button prefers a checked connecting journey using the expanded dataset.

Reproduce the import using `.venv\Scripts\python.exe -m database.railway_import`, or start the normal launcher, which creates the new database when absent. The frontend shows the timetable source and searchable coverage. Direct and alternative searches continue using the passenger recommendation policy and existing bounded validation.
