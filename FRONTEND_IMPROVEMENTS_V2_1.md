# ALTRAIL INDIA V2.1 development report

For the subsequent distinct recommendation update, see [Passenger recommendation policy](RECOMMENDATION_POLICY.md). The test totals and dated measurements below are retained as the historical V2.1 baseline.

## Team requirements and implementation

The existing NiceGUI dashboard and FastAPI backend retain the ALTRAIL Signature palette, layouts, shared components, authentication, and separate imported and synthetic datasets. The changes support the frontend team's local academic demonstration.

| Area | Previous behavior | V2.1 behavior |
| --- | --- | --- |
| Registration | Twelve-character minimum | Six-character local minimum, optional API confirmation, mandatory confirmation in the interface, inline errors and strength feedback |
| Budget | Manual amount | ₹100–₹10,000 slider in ₹100 increments, initial ₹1,500, four quick selections, custom amount and no limit |
| Navigation | Module menu and separate return controls | In-app Back history and Home breadcrumb; planner, results and comparison state retained |
| Planner | Date field and advanced filters | Today and Tomorrow shortcuts, required fields, reset filters, full reset, and synchronized budget controls |
| Search | Fare filters could exclude unpriced imported services | Unknown fares remain unknown; budget-selected journeys are marked affordability-unconfirmed; known totals above the limit are rejected |
| Results | Ranked list | Category counts, all/direct/connecting tabs, sort controls, operating weekdays and dated transfer timeline |
| Feedback | Existing errors and notices | Loading state, duplicate-submit prevention, retry controls, bounded search warnings and verified alternative-date coverage |

Passwords remain salted scrypt hashes. The local policy is intended for academic use. Production and administrator provisioning enforce a minimum of 12 characters. Set `ALTRAIL_ENV=production` and optionally `ALTRAIL_PASSWORD_MIN_LENGTH` for a stronger deployment policy. Existing accounts remain compatible.

Budget applies to all train legs per passenger. An unknown fare cannot establish affordability; fare-based scoring is unavailable in the current imported snapshot and weights are normalized to known criteria. Synthetic estimates remain labelled. The planner starts with no budget limit while the slider is positioned at ₹1,500.

The in-app Back button restores the previous meaningful module. Native browser Back/Forward does not reconstruct the full NiceGUI module history. Train Explorer details support returning to the train list. Account transitions clear private history and backend authorization still governs protected requests.

## Imported railway verification

The backend uses `data/railway_timetable.db` for its imported catalogue and `data/altrail_india.db` for accounts. Read-only SQL verified 8,958 stations, 3,819 trains, 207,857 ordered stops, 24,873 operating-day records, zero fare records, `integrity_check=ok` and zero foreign-key violations. See [data quality](DATA_QUALITY_REPORT.md) for the 1,389 excluded trains and source revision. No timetable rows were added.

Post-change integrity checks also passed for the original and expanded demonstration databases. Account, saved-journey, history and timetable record counts match the verified backups in all three databases.

Previously, overly strict source timing validation and missing-fare filters prevented timetable searches. Search limits and slow enumeration also affected some combinations. The earlier import corrections, exact station transfer logic, intermediate-stop checks, overnight offsets and bounded graph search are retained. This release specifically corrects budget-only searches with unknown fares. Station aliases and mapped city terminals remain separate from exact-station transfers.

Read-only timetable searches on 19 December 2026 with Any class, no budget and at most one transfer produced the following results. These are snapshot-derived schedules, not live railway availability.

| Station codes | Example direct train | Direct discovered | Connecting discovered | Search capped |
| --- | --- | ---: | ---: | --- |
| PUNE → CSMT | 12128 | 17 | 983 | Yes |
| CSMT → PUNE | 12127 | 16 | 984 | Yes |
| PUNE → NGP | 12113 | 1 | 560 | No |
| PUNE → HYB | 12701 | 2 | 998 | Yes |
| PUNE → SBC | 16529 | 1 | 834 | No |
| MMCT → NDLS | 12951 | 2 | 669 | No |
| NDLS → MAS | 12622 | 3 | 549 | No |
| PUNE → AJNI | None | 0 | 169 | No |

Independent bounded enumeration agreed exactly with BFS and schedule-aware Dijkstra for the Pune–Ajni search. One example uses 11042 from PUNE at 09:35 to CSMT at 13:45, followed by 12139 at 15:00 to AJNI at 05:35 on 20 December. The transfer is 75 minutes and the fastest journey takes 1,200 minutes. The timetable source has no verified fare, class, seat or calendar-exception records. Collection date is unverified. The results are not proof of today's actual train operations.

## Changed files

- Frontend: `frontend/accounts.py`, `frontend/dashboard.py`, `frontend/layout.py`, `frontend/navigation.py`, `frontend/calculated.py`, `frontend/connected_pages.py`, `frontend/state.py`.
- Backend and algorithms: `backend/auth.py`, `backend/api.py`, `backend/journey_service.py`, `algorithms/timetable_graph.py`, `algorithms/validation.py`.
- Tests: `tests/test_v2_1.py`, `tests/test_frontend_milestone.py`, `tests/test_imported_timetable.py`, `tests/test_full_stack.py`.
- Documentation: `README.md`, `USER_GUIDE.md`, `STARTUP_GUIDE.md`, `TEAM_HANDOVER.md`, `API_GUIDE.md`, `DEPLOYMENT_GUIDE.md` and this report.
- Backup: `.gitignore` excludes `backups/`; the verified source archive and SQLite backups are stored locally under `backups/v2_1_verified/`.

## Testing and startup

The original suite passed 88 tests before changes. The final full suite passed 91 tests in 76.95 seconds. The regression suite covers local and production registration, confirmation, existing account login, budget controls, swap, reset, navigation history, restored planner stations after details and results, sorting and imported missing-fare behavior. The launcher successfully restarted both services. The frontend and API documentation returned HTTP 200. Backend health returned imported mode and password minimum 6. A live API request with a ₹1,500 budget and Any class returned 169 connecting journeys and zero direct journeys for PUNE → AJNI on 19 December 2026. A direct-only PUNE → CSMT request using the same settings returned 17 journeys, including 12128 with a null fare and an unconfirmed budget status.

The normal launcher opened the dashboard. Both browser automation runtimes failed to initialize because their kernel asset path was unavailable. Actual visual checks at desktop, tablet and mobile widths and browser Back/Forward remain pending. Automated NiceGUI interaction tests ran successfully, including the theme control.

From Windows CMD in the project directory, run `START_ALTRAIL_INDIA.bat`. It defaults to imported mode. The dashboard is available at [localhost:8080](http://127.0.0.1:8080/) and the [API docs](http://127.0.0.1:8081/docs) on port 8081. Use `START_ALTRAIL_INDIA.bat -Synthetic` only after stopping the verified ALTRAIL processes to switch modes.
