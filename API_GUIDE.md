# Local FastAPI contract

Initialize the database, then serve the existing backend through the project virtual environment:

```cmd
.venv\Scripts\python.exe -m database.seed
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m uvicorn backend.api:app --host 127.0.0.1 --port 8081"
```

Open [interactive API documentation](http://127.0.0.1:8081/docs). The NiceGUI app uses port 8080. The backend runs independently, serves its OpenAPI document, and keeps its development listener on loopback.

| Access | Method and path | Purpose |
| --- | --- | --- |
| Guest | GET `/health`, `/stations`, `/trains` | Check service identity and find stations and trains with `q` and `limit`. Train search accepts an optional station code in `station`. |
| Guest | GET `/trains/{code}/schedule`, `/trains/{code}/fares` | Read ordered stops, weekly service days, and documented fare pairs. The dedicated fare endpoint takes `source` and `destination`. |
| Guest or user | POST `/journeys/search`, `/journeys/compare` | Search and rank dated routes. Compare one to three keys from the same search. |
| Guest | POST `/auth/register`, `/auth/login` | Create a regular account using `name`, `email`, `password` and optional `confirm_password`, or sign in using `email` and `password`. Local registration requires 6–128 characters by default. |
| User | GET, PATCH `/auth/me`, POST `/auth/logout` | Read the signed-in profile, edit its display `name`, or revoke the bearer token. |
| User | GET, DELETE `/history` | Read up to 100 of your latest searches or clear your history. |
| User | GET, POST `/saved`, DELETE `/saved/{saved_id}` | Read, save or remove owned journey snapshots. Saving takes `history_id` and `journey_key`. |
| User | GET, PUT `/preferences` | Read or replace `travel_class`, `preference`, and `dark_mode`. |
| Admin | GET, POST `/admin/imports` | Read the import log or submit `tables`, a mapping of five dataset names without extensions to CSV text. |
| Admin | GET, POST, PUT, DELETE `/admin/records/{table}` | List up to 500 records or add, edit or remove stations, trains or fares. Supply a complete row for writes. The row key identifies edits and deletes. |
| Admin | PUT `/admin/schedules/{code}` | Atomically replace ordered `stops` and `weekdays` for an existing train. The stop objects omit `train_code`. |
| Admin | GET `/admin/analytics` | Aggregate authenticated attempts by date, source, destination and preference. Includes fare, duration, transfer count and direct/connecting distributions for top synthetic results. Empty counts are arrays and missing averages are null. |

Search example:

```json
{
  "source": "NDLS",
  "destination": "CSMT",
  "journey_date": "2030-02-11",
  "travel_class": "Sleeper",
  "max_changes": 2,
  "min_transfer_minutes": 25,
  "max_duration_minutes": 1440,
  "budget_paise": 100000,
  "preference": "Lowest fare"
}
```

Dates use ISO format. Times in journey results carry the `+05:30` offset. Fare estimates are integer paise and durations are integer minutes. Omitted class and preference use the authenticated user’s saved defaults when present. Send the returned effective `request` alongside the `keys` to compare. A search with zero routes returns HTTP 200 and an empty `journeys` array. `history_id` is null for guests. Use `truncated` and `has_more_results` to differentiate search limits from the 50-result response limit.

An empty search also returns `empty_search.explanation` and `empty_search.alternative_dates`. The planner checks up to the next seven calendar days using the same class, budget, transfer rules and duration and returns up to three dates with a discovered route. When the timetable lacks a directed path, the date list is empty. `empty_search` is null for searches with journeys. Date suggestions use the configured synthetic dataset and have no seat availability information.

The passenger search returns one representative per ordered train-number and service-date combination with the same actual endpoints and number of changes. Other validated options appear in `transfer_variations`. `candidate_count` counts the raw feasible journeys; `direct_count` and `connecting_count` count exact-station options, and `nearby_count` counts alternative-endpoint options. `distinct_direct_count`, `distinct_connecting_count` and `distinct_nearby_count` count distinct recommendations. `has_more_results` indicates that a category contains more than ten recommendations. `nearby_alternatives` defaults to true, `nearby_radius_km` accepts 10, 25, 50 or 100; `coverage_notes`, `nearby_radius_searched_km` and `nearby_stations_checked` identify search coverage and `truncated` flags bounds. A `nearby` object identifies the requested endpoints and straight-line differences. `check_availability`, `availability_class` and `reservation_quota` request authorized quote checks when a provider is configured. The currently unconfigured provider cannot establish fares or seats. Research callers may use the raw exact journey service or flatten the passenger result groups and variants.

Use the login token as an `Authorization: Bearer …` header. Tokens expire after 12 hours or on logout. The server stores token digests and returns public user fields only. Validation errors use 422, missing credentials use 401, forbidden roles use 403, absent records use 404, and conflicts use 409. The API redacts rejected input from validation errors.

The NiceGUI adapter maps hours to minutes and rupees to integer paise. It keeps the token in a process-local registry keyed by a signed HttpOnly browser session ID and sends the token only in the authorization header. The API continues to enforce ownership and administrator roles. The frontend keeps calculated results separate from presentation fixtures.
