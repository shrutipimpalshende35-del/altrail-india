# Nationwide railway database upgrade — version 6

**Verified 20 December 2026.** ALTRAIL INDIA uses historical timetable records and an independently published railway station directory. Passengers must verify actual operations before travel. Current fares, seat status, cancellations and date-specific service changes remain unavailable.

## Measured database coverage

| Measurement | Previous version 5 | Updated version 6 |
| --- | ---: | ---: |
| Directory station codes | 8,965 | 9,887 |
| Stations with recorded passenger schedules | 7,349 | 7,360 |
| Directory stations without passenger schedules | 1,616 | 2,527 |
| Searchable trains | 4,777 | 4,831 |
| Ordered stop records | 246,164 | 247,082 |
| Operating weekday records | 29,993 | 30,343 |
| Overnight trains | 1,712 | 1,730 |
| Searchable trains with leading-zero numbers | 167 | 171 |
| Identifiable trains with unavailable schedules | 361 | 307 |
| Usable geographic coordinates | 8,697 | 9,707 |
| Stations with nonempty city metadata | 20 | 1,386 |
| Stations with nonempty state metadata | 4,397 | 8,814 |
| Recorded alternate station names | 0 | 2,462 |
| Verified fare/class/calendar-exception records | 0 | 0 |

The database gained 922 directory codes, 54 searchable trains, 918 ordered stops and 350 weekday records. The 922 supplementary codes currently lack matching passenger timetable services. The 11 additional schedulable stations gained service coverage through timetable recovery. An independent SQL comparison against the previous database found zero lost station identifiers, train identifiers, dated stop events or weekday records. The 7,360 schedulable stations make up about 74.44% of the expanded directory. This is a directory-specific coverage measure. A compatible, contemporaneous total of nationwide operational passenger stations and trains was unavailable, so a national coverage percentage is not stated.

## Data sources and licensing

| Source | Status and use |
| --- | --- |
| [Indian-Railway-Data](https://github.com/prasenjit-27/Indian-Railway-Data) | MIT-licensed community snapshot, revision `1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa`. Original collection date unverified. The local source was downloaded 17 December 2026 and supplies train schedules and weekly calendars. |
| [BharatAtlas railway stations](https://bharatlas.com/view/ir_stations) | Release r2, CC BY 4.0, downloaded 20 December 2026. The publisher credits CRIS, PM GatiShakti and Wikidata. The layer's collection date is not established. The 9,483 published directory rows supply additional identifiers, names, locations and recorded city/state metadata. |
| [Indian Railways passenger station list](https://indianrailways.gov.in/station_name.pdf) | Used to corroborate Naharlagun (NHLN) and Jiribam (JRBM), with entries indexed on pages 119 and 116, respectively. The official document is a verification reference. The imported station records come from the licensed BharatAtlas layer. |
| [Ministry of Railways timetable catalogue](https://data.gov.in/catalog/indian-railways-train-time-table) | The published catalogue was updated on 24 January 2018. The page did not expose a current resource download during this investigation. The old route tables do not establish a current national operating calendar. |
| [DataMeet Railways](https://github.com/datameet/railways) | CC0 historical station, train and stop data. Published stop schema lacks an operating-weekday field. Combining old schedules with unrelated current-date calendars could produce incorrect recommendations. |
| [Indian Railways GTFS](https://github.com/Neo2308/indianrailways-gtfs) | README reports generation in November 2025. The repository does not establish a redistribution licence for the feed. The feed was therefore excluded from the import. |
| [RailPull](https://github.com/shwetankg07/railpull) | Published code describes a July 2026 data crawl but does not distribute its timetable output. No crawler was run. |
| [Indian Railways/PRS](https://www.indianrail.gov.in/), [NTES](https://enquiry.indianrail.gov.in/mntes/), [CRIS](https://cris.org.in/) | Official enquiry services and railway system information. A complete, current bulk timetable with verified reuse rights was not established. |
| [IRCTC TIES policy](https://contents.irctc.co.in/en/TIES_Policy.pdf) | Registered integration is available under the official enquiry-service scheme, subject to its eligibility requirements and fees. No authorized API account or credentials are configured. |

The [BharatAtlas GeoJSON download](https://data.bharatlas.com/transport/ir-stations-merged/r2/IR_Stations_Merged.geojson) has SHA-256 `ccef2b9847aa8fbed89e0648c1eac948cec49930c9bf1428835c0ac56e5cb871`. Credit BharatAtlas (CRIS, PM GatiShakti and Wikidata), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), release r2 and the transformations in this report when redistributing the supplemented directory. Preserve the MIT dataset's copyright and licence notice. No protected services were crawled and no subscription was purchased.

## Validation and station search

- The supplement accepts unique, consistently coded government-origin records with high or medium code-match confidence. The independently corroborated NHLN identity was accepted without a coordinate because the geographic match was weak. The official list also corroborated JRBM's state as Manipur.
- 1,381 supplemental records lacked confirmed identity/location criteria and 82 existing-code matches had conflicting geography or incompatible names. These matches were excluded. Existing usable coordinates were retained.
- 3,511 missing state fields, 1,106 missing city fields and 89 missing/unusable station coordinates were filled on compatible existing records. State spelling variants were standardized. The 922 added codes retain their source names, and 2,462 alternate names are searchable. Exact codes and complete expanded station names rank before partial matches, including NGP independently from NGPB. The train catalogue resolves supported legacy station codes and filters out pass-through-only timetable points for a station-specific passenger search.
- The importer preserves timetable events already accepted by version 5. For newly recovered trains it restricts boarding/alighting to the explicitly declared route endpoints when an extra terminal arrival/departure had caused rejection. It keeps the actual published boarding departure and alighting arrival. Other stop times, sequence, operating weekdays and chronology still validate. It never invents missing times or weekly operating days.
- 307 identifiable source trains remain unavailable for dated search. Their reasons include missing/unexpected times (130), inconsistent chronology (96), terminal disagreements (39), missing stop lists (22), unsupported day offsets (16), repeated stop stations (2) and unknown stop stations (2). Another 70 raw records have invalid train identifiers or names.
- The direct search retains its valid discoveries before applying the connecting-route candidate bounds. BFS, schedule-aware Dijkstra, transfer validation and weighted ranking remain in use. Geographic alternatives have explicit radius and time limits, and different-terminal transfers require separate ground travel arrangements. Grouped recommendations initially display up to ten distinct journeys per section, with more groups accessible through Show More. All valid transfer variations retain recorded intermediate stops and weekdays.
- Existing stop-station and service-day indexes are retained. An indexed city lookup supports city-terminal search, and station name aliases are stored with foreign-key references. Integrity checks reported `ok` with zero foreign-key violations.

## Regional verification

The [final verification JSON](research/nationwide_upgrade_final_20261220.json) records 64 direct-query cases plus independent connecting and nearby checks. There were 59 successful direct queries, including 29 small-station queries and two recovered-schedule cases. Direct results were compared with independent dated enumeration. Across the 31 regional groups, 29 had at least one verified result. No direct timetable was found for the sampled NHLN–HMY, MNDP–GHY and BHRB–SCL pairs in the seven-day window (21–27 December). The separate BHRB–JMRA sample was supported. No boardable schedules were found for labelled Arunachal Pradesh or Meghalaya stations in this historical snapshot.

Examples use Any class, no budget, 48-hour maximum duration, and no changes unless indicated. All train numbers and dates are from the imported historical snapshot.

| Route | Boarding date | Direct examples | Distinct direct choices |
| --- | --- | --- | ---: |
| PUNE → CSMT | 21 Dec 2026 | 11008, 11010 | 19 |
| ADI → BRC | 21 Dec 2026 | 04727, 06502 | 47 |
| JU → PPR | 21 Dec 2026 | 04858 (recovered), 54704 | 4 |
| R → DURG | 21 Dec 2026 | 08787 (recovered), 07004 | 35 |
| NDLS → CNB | 21 Dec 2026 | 12004, 12034 | 25 |
| JAT → PTK | 21 Dec 2026 | 14034, 18102 | 4 |
| SBC → MYS | 21 Dec 2026 | 06202, 12007 | 17 |
| ERS → TVC | 21 Dec 2026 | 12075, 12432 | 15 |
| JRBM → SCL | 21 Dec 2026 | 52566 | 1 |

The actual connection-only check for Raipur (R) to Dibrugarh (DBRG) on 19 December 2026 returned zero direct journeys and one connecting journey. Independent enumeration agreed with BFS and Dijkstra. Train 15611 leaves R at 06:05 on 19 December and arrives NJP at 09:15 on 20 December. Connection train 12236 leaves NJP at 12:05 and arrives DBRG at 05:45 on 21 December. Waiting is 170 minutes and total time is 2,860 minutes (47 h 40 min). NGPB–CSMT on 19 December found zero exact journeys and 372 distinct nearby groups within 10 km, including train 12290 from NGP to CSMT.

The [station coverage CSV](research/nationwide_station_coverage_final_20261220.csv) lists every directory station with its code, source contribution, city/state, number of timetable services, and boarding/alighting coverage. Previous research files and their observations are preserved.

All 106 project tests passed, including the 104-test baseline and two new nationwide regressions. A separate NiceGUI test with the actual upgraded timetable passed, for a combined total of 107 passing checks. The frontend search verified recovered train 04858 on JU → PPR and the directory-only label for NHLN. Local HTTP endpoint checks confirmed the recovered route, Pune–Mumbai direct trains, the Raipur–Dibrugarh connecting journey, and Nagpur nearby alternatives. Both services restarted and the dashboard returned HTTP 200. Microsoft Edge visual inspection could not run because the browser automation runtime failed to initialize.

## Reproducing and maintaining the import

1. Follow [REAL_DATASET_GUIDE.md](REAL_DATASET_GUIDE.md) to obtain the original MIT-licensed timetable files.
2. Download the attributed BharatAtlas release to `data/nationwide_sources/IR_Stations_Merged.geojson` and verify its SHA-256.
3. Back up `data/altrail_india.db` and `data/railway_timetable_nationwide.db` using SQLite's backup API. Stop the frontend and backend during a production database update.
4. From the ALTRAIL INDIA workspace run `.venv\Scripts\python.exe -m database.railway_import`. The importer validates data before replacing timetable tables in a transaction and detects identical imported inputs. The account database is excluded from timetable import.
5. Run `.venv\Scripts\python.exe -m pytest -q` and then `START_ALTRAIL_INDIA.bat -NoBrowser`.

The read-only regional verification script can be reproduced with a new report and CSV filename to avoid replacing historical research records:

```cmd
.venv\Scripts\python.exe -m research.verify_nationwide_upgrade --database data/railway_timetable_nationwide.db --report research/new_nationwide_verification.json --coverage research/new_nationwide_coverage.csv
```

The current verification used a separate staged database and temporary test account databases. The source data files remain unchanged. The primary account database and previous timetable were backed up under `backups/nationwide_upgrade_20261220_144326/` and again immediately before activation under `backups/nationwide_activation_20261220_144852/`. The account database's SHA-256 was unchanged after activation. The final application uses the existing account database and upgraded timetable path, and the academic six-character password minimum is preserved.
