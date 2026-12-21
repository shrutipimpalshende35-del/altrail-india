# Imported timetable data quality

The tables below describe the previous version-4 import. Version 5 extended coverage through validated recovery of passenger stops. See the [version-6 nationwide database upgrade](NATIONWIDE_DATABASE_UPGRADE.md) for current measurements and remaining exclusions, and [Nationwide coverage](NATIONWIDE_COVERAGE.md) for the version-5 results. Historical counts are preserved for comparison.

Version-5 geography audit found 8,697 stations with usable source coordinates within the nationwide bounds and 268 with missing or unusable coordinates. Of 8,965 directory records, 7,349 have at least one passenger event backed by an operating weekday. The new geographic search excludes zero/invalid coordinates and never infers proximity from station name similarity. These coordinates are source records and have not been independently calibrated. An indexed latitude/longitude bounding-box lookup narrows candidates before Haversine distances are calculated.

## Snapshot inspection

The public repository publishes the snapshot under MIT. The data files were acquired from revision `1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa`. The import ran on 17 December 2026 UTC. The snapshot contains legacy station codes and the repository does not establish the timetable collection date. [Source repository and schema](https://github.com/prasenjit-27/Indian-Railway-Data/tree/1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa)

| Record type | Measured count |
| --- | ---: |
| Raw stations | 8,990 |
| Imported stations | 8,958 |
| Raw trains | 5,208 |
| Imported searchable trains | 3,819 |
| Accepted train numbers with leading zeros | 141 |
| Imported stop records | 207,857 |
| Operating weekday records | 24,873 |
| Imported trains that end after day one | 1,075 |
| Accepted source whole-route distances | 3,800 |
| Accepted cumulative distance checkpoints | 3,819 |
| Verified classes, fares or calendar exceptions | 0 each |

## Exclusions

The import recorded the first rejection reason for each rejected row. A train may have additional problems after the first reported issue. Checks found no duplicate station or train keys among otherwise valid identifiers. Missing or ambiguous operating weekdays never default to daily service. All accepted trains in this snapshot had at least one recorded weekday.

| First reason | Count |
| --- | ---: |
| Invalid station code or name | 32 |
| Inconsistent stop chronology | 84 |
| Missing or unexpected arrival or departure | 765 |
| Repeated station on a train route | 301 |
| Unknown station referenced by a train | 156 |
| Invalid train number or name, including suffixed identifiers | 70 |
| Missing or unsupported journey-day value | 10 |
| Declared terminal disagrees with route | 3 |
| **Trains excluded in total** | **1,389** |

The initial import excluded trains such as `12951` and `12616` because adjacent points shared a published minute. Validation now accepts nondecreasing timestamps at pass-through points while strictly ordering consecutive passenger events. Rows with equal arrival and departure at an intermediate station are visible in Train Explorer with boarding and alighting marked unverified. The route planner skips those points when boarding or alighting.

Station metadata keeps source coordinates, state, zone and address when present. There are 4,566 missing state values and 267 coordinate pairs of `0, 0`. Those pairs remain recorded as supplied and have no geographic use in the planner. City names come from the source when present or from the curated major-terminal map. Train category is a separate source field and does not determine a travel class. The normalization maps the snapshot’s historical `CSTM` and `BCT` codes to `CSMT` and `MMCT`. It preserves the raw source files, leading zeros and explicit journey-day offsets. Times are interpreted in India Standard Time. [Central Railway Mumbai map](https://rb.indianrailways.gov.in/uploads/directorate/civil_engg/pdf/2022/CR%20CSTM%20Mumbai%20Divn%20Map%202022.pdf#page=1) · [Western Railway station reference](https://wr.indianrailways.gov.in/cris/uploads/files/1747654690625-ZDMP_Part-II%202025.pdf#page=39)

SQLite reported `integrity_check=ok` and zero foreign-key violations. Source hashes and setup are in the [dataset guide](REAL_DATASET_GUIDE.md).

The 3,819 cumulative distance checkpoints all represent origins. Journey details can show the source distance for a ride that spans the full train route. Intermediate legs have no distance estimate in this snapshot.
