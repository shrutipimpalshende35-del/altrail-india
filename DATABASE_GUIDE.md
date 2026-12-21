# Database guide

ALTRAIL INDIA uses two separate SQLite files created during setup.

| File | Purpose |
| --- | --- |
| data/altrail_india.db | Users, salted password hashes, revocable sessions, preferences, owned search history and saved journeys, plus the 10-station synthetic timetable. |
| data/railway_timetable_nationwide.db | The historical timetable, ordered stops, weekly calendars, station metadata and aliases, import provenance and excluded-train reasons. It is read-only during imported passenger searches. |

The table definitions are in `database/schema.sql` and `database/railway_import.py`. Foreign keys protect relationships, parameterized SQL handles passenger inputs, and transactions protect account and import updates. Each train stop includes a position and date offset so an intermediate boarding can refer to the real start weekday of an overnight train.

## Verified baseline, 20 December 2026

| Quantity | Actual |
| --- | ---: |
| Station codes | 9,887 |
| Searchable trains | 4,831 |
| Ordered timetable stops | 247,082 |
| Operating-day records | 30,343 |
| Stations with passenger timetable service | 7,360 |
| Stations with usable coordinates inside the defined India bounding box | 9,707 |
| Identifiable trains with unavailable schedules | 307 |

Source attribution, exclusions and scope are recorded in [NATIONWIDE_DATABASE_UPGRADE.md](NATIONWIDE_DATABASE_UPGRADE.md). The community timetable is under MIT licence with its original licence included. The BharatAtlas station directory is CC BY 4.0, release r2. It credits CRIS, PM GatiShakti and Wikidata. Both have unverified collection dates. The package includes original licensed sources and initialization code.

## Initialization and preservation

Run `python -m database.seed` to initialize the primary database, and `python -m database.railway_import` to normalize the imported data. Re-running the importer on the same source hashes and normalizer version reuses the existing import. Never replace an existing account database with a newly seeded database. For deployment keep the project data directory on persistent writable storage; if upgrading, preserve both generated databases and both source directories. Use the online backup API and recovery procedure in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

The dataset holds zero verified fare, class or calendar-exception records. Fares and seat status remain unavailable until an authorized provider supplies them. The independent synthetic 50-station/100-service benchmark results are documented separately in [RESEARCH_RESULTS.md](RESEARCH_RESULTS.md).
