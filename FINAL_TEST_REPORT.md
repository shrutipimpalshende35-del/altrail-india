# Final handover test report

Verification date: 20 December 2026. Windows, Python 3.13.17, imported historical timetable mode.

## Audit and preservation

- The existing working source and both original SQLite files were backed up before the handover. SQLite online backups passed integrity and foreign-key checks.
- Both original database SHA-256 fingerprints matched after restarting the original frontend and backend. Source application code was preserved. The release copy changes documentation and one asynchronous test's wait conditions only.
- Original services returned healthy imported mode and the dashboard returned HTTP 200.

## Fresh installation

- A clean workspace extraction created its own Python 3.13 virtual environment and installed every pinned requirement from requirements.txt. pip check reported no broken requirements. Direct imports of NiceGUI, FastAPI, Pandas, NumPy, Plotly and Pytest succeeded.
- Primary database initialization accepted 70 synthetic dataset rows, rejected zero. Timetable importer rebuilt 9,887 stations, 4,831 trains, 247,082 ordered stops and 30,343 operating-day records, including 7,360 routable stations and 9,707 usable coordinates. The database passed integrity and foreign-key checks. These counts match the original.
- Both services started successfully in the clean environment on isolated ports 8084 and 8083. The original local application was not used for account testing.
- Fresh environment full suite: **110 passed in 62.53 seconds**. This includes all earlier baseline tests and three Simplified Smart Edition regression tests.
- An earlier rerun of the original suite had 109 passes and one failure when the test tried selecting the destination before both asynchronous autocomplete replies were ready. The release test now waits for both fields and for rendered cards. No assertion was removed and no application behavior was changed.

## Edge desktop and mobile-width verification

Actual Microsoft Edge pointer interactions passed at desktop width 1280 px and mobile width 430 px. Both desktop and narrow runs exited successfully.

| Check | Result |
| --- | --- |
| Dashboard and five navigation items | Passed |
| Source/destination station autocomplete | Passed |
| Empty planner error explanation | Passed |
| All eight independent advanced checkbox combinations at both widths | Passed |
| Direct-only and default-on Smart Finder | Passed |
| Imported verified connection and nearby option | Passed |
| Recommendation explanation and expandable timeline | Passed |
| Guest route comparison | Passed |
| Six-character academic registration and login | Passed |
| Saved journey creation | Passed |
| Account settings, dark/light appearance and persistence after reload | Passed |
| Ordinary account hides administration and analytics controls | Passed |
| Mobile drawer, planner and horizontal viewport fit | Passed |

In the separate test database, one account, one saved journey, one search history record and one preference record persisted after browser reload. Primary SQLite integrity check returned ok; no foreign-key violations. An unauthenticated administrative API query returned 401. Automated authorization tests separately verify ordinary and admin access and the stronger production password policy. No test account or session is included in the team distribution.

## Dated imported timetable cases

Date 22 December 2026, Any class, no budget. Search with direct-only exact stations, or Smart Finder with at most one change, 25-minute transfer minimum, 48-hour maximum duration, and 25 km nearby radius; city flags disabled for these queries.

| Query | Direct groups | Connecting groups | Nearby groups | First example trains |
| --- | ---: | ---: | ---: | --- |
| PUNE to CSMT direct-only | 20 | 0 | 0 | 12128 PUNE to CSMT |
| R to DBRG smart | 0 | 1 | 1 | 15611 R to NJP; 12236 NJP to DBRG |
| NGPB to CSMT smart | 0 | 0 | 357 | 12290 NGP to CSMT |

Both Smart Finder queries reported a bounded-search truncation. The counts describe discovered groups, and the passenger view starts with up to ten distinct recommendations. The genuine R to DBRG example required a same-station change at NJP. These are historical timetable results, with no current fare or live availability claims.

## Release and deployment

The release contains source, tests, licensed original source datasets, synthetic fixtures, existing research files, setup and startup scripts, environment example and project documentation. No virtual environment, original or test SQLite file, account, cache, credential, session token, or backup is packaged. The final archive is checked for integrity and extracted separately for file verification. The project uses a single host, two loopback services, and an HTTPS reverse proxy for future public hosting. Production secrets, host/proxy verification, monitoring, rate limiting, public deployment and load tests remain deployment tasks. This is a verified local deployment rehearsal, not a claim of live public deployment.

## Final independent packaged installation verification

Completed 20 December 2026 on Windows. The Desktop deployment ZIP was extracted to a new temporary workspace directory. The directory initially had no Python environment and no generated database files.

- Executed the packaged `SETUP_ALTRAIL_INDIA.bat` directly. Exit code 0. It created a new Python 3.13.17 environment, installed the complete pinned requirements, passed pip check, seeded 70 synthetic records and imported the historical timetable. All ten pinned versions matched the requirements; no dependency changes were required.
- Fresh SQLite files passed integrity and foreign-key checks. The account database contained zero users. Imported counts matched the baseline (9,887 stations, 4,831 trains, 247,082 ordered stops, 30,343 operating-day records, 7,360 routable stations and 9,707 usable coordinate records).
- Ran the complete packaged test suite using that new environment. **110 passed in 98.80 seconds**.
- Executed the packaged `START_ALTRAIL_INDIA.bat -NoBrowser`. Verified the actual isolated package processes at 8080 and 8081. Both health endpoints returned OK in imported mode, the dashboard returned HTTP 200 with the official tagline, and the unauthenticated administrator API returned HTTP 401.
- Verified the following live local API queries from the isolated installation on 22 December 2026, Any class and no budget.

| Journey | Distinct direct | Distinct connecting | Distinct nearby | Verified example |
| --- | ---: | ---: | ---: | --- |
| PUNE to CSMT, direct-only | 20 | 0 | 0 | Train 12128 |
| R to DBRG, Smart Finder | 0 | 1 | 1 | Trains 15611 and 12236, same-station connection at NJP, 170 min wait |
| NGPB to CSMT, Smart Finder | 0 | 0 | 357 | Train 12290 from NGP, 0.92 km recorded straight-line distance from NGPB |

The smart queries reported search truncation. Each example is from the imported historical timetable; fare and seat data are unavailable. The recommendations remain bounded and passenger display is capped initially at ten distinct choices.

- Reviewed deployment guidance and the example environment configuration. It contains no real secrets and covers Python version, private backend, HTTPS, secure sessions, 12-character production password floor, persistent SQLite data, startup, health checks, backup and recovery. Clarified the manual imported-mode startup commands and set the missing imported mode variable in the side-by-side instructions. Application code and package dependency pins remain unchanged.
- Rebuilt the release with the documentation-only corrections and verification record, retaining the same application files that passed the clean installation. The original application services were restored and returned healthy status; both original SQLite fingerprints matched their pre-verification values. No public deployment was attempted.
