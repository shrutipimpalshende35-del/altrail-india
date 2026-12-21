# Simplified Smart Edition release verification

Verified 20 December 2026 on Windows using Python 3.13 and the existing project environment.

## Application checks

- Pytest: 110 passed in 65.62 seconds, including three new simplified-feature regression tests. Existing navigation and recommendation tests were updated for the intended interface changes.
- Microsoft Edge desktop (1280 px): actual pointer interactions verified exact direct search, Why This Journey, expandable timeline, guest comparison, verified connecting-only example, nearby station alternative, local registration and login with six characters, authenticated search and a saved journey.
- Edge narrow viewport (430 px): sidebar menu, advanced independent checkbox selections, master option and horizontal viewport fit verified.
- The browser used a separate freshly initialized account database and rebuilt timetable. No test account or saved journey was written to the existing account database.
- Main backend and frontend were restarted in imported mode. Both health endpoints returned OK. Dashboard returned HTTP 200.

## Read-only timetable verification

December 22, 2026, Any class, no budget. Direct-only uses zero changes; Smart Finder uses at most one change, 25-minute minimum transfer, 48-hour maximum journey and a 25 km nearby radius. City alternatives were disabled for these specific checks.

| Query | Distinct direct | Distinct connecting | Distinct nearby | Example trains and boarding/arrival |
|---|---:|---:|---:|---|
| PUNE to CSMT, direct-only | 20 | 0 | 0 | 12128 PUNE–CSMT |
| R to DBRG, smart | 0 | 1 | 1 | 15611 R–NJP, 12236 NJP–DBRG |
| NGPB to CSMT, smart | 0 | 0 | 357 | 12290 NGP–CSMT |

The two Smart Finder examples reported truncation due to bounded search. Discovered journeys are valid timetable candidates, and counts represent the bounded search, not exhaustive national results. The passenger interface initially presents at most ten distinct recommendations.

## Data and package checks

- Original primary SQLite and nationwide SQLite SHA-256 fingerprints matched their pre-edit values after the services restarted.
- Original station directory: 9,887 codes, 4,831 searchable trains, 247,082 ordered stops, 30,343 operating-day entries, 7,360 searchable stations, 9,707 with geographic coordinates.
- A separate extracted candidate release generated a fresh synthetic primary database and imported the licensed historical timetable plus station directory. The four timetable table counts matched the original exactly; integrity was `ok` and foreign-key check returned zero rows.
- Source files are accompanied by the original MIT licence and source/revision record, and BharatAtlas CC BY 4.0 attribution in NATIONWIDE_DATABASE_UPGRADE.md. The package excludes the original databases, environment, backups, credentials and session storage.
- Extraction, initialization and browser verification used the existing installed Python environment. A new dependency download was not performed.

## Limitations

The snapshot has no verified current fares, class records, seat availability, PNR or date-specific operating exceptions. Regional coverage varies; some directory stations have no services, coordinates or verified city mapping. All fares, availability and actual travel schedules require independent railway enquiry. Live provider integration requires authorized access. Public deployment requires the stronger password policy and HTTPS configuration documented in DEPLOYMENT_GUIDE.md.
