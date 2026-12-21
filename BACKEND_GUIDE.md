# ALTRAIL INDIA backend guide

The backend milestone runs independently of the NiceGUI screens. Start with the [dataset and setup guide](DATASET_GUIDE.md), try the [API contract](API_GUIDE.md), then follow the [algorithm guide](ALGORITHM_GUIDE.md).

## Data in SQLite and Python

SQLite stores relational tables in one file at `data/altrail_india.db`. A station’s primary key is its code, such as `PUNE`. A train stop refers to that code with a foreign key. SQLite rejects a stop that references a missing station. Train stop position and train code form a composite primary key, which lets different trains both have a first stop.

CRUD stands for Create, Read, Update, Delete. `INSERT` saves a row, `SELECT` reads it, `UPDATE` changes it, and `DELETE` removes it when references permit. A question mark in SQL stands for a supplied value. For example, `SELECT name FROM stations WHERE code=?` receives the code as a separate parameter. When an operation needs several changes, a transaction commits together or rolls back together. Imports use an additional savepoint so a failed import can still record its failure.

`Station`, `Train`, `TrainStop`, `JourneyLeg`, `Journey`, and `User` are Python dataclasses. SQLite tables persist rows across app restarts. Dataclasses give a running Python function understandable records with named attributes. The Pydantic `SearchRequest` validates incoming values before the routing code runs. `RoutePreference` is an enum, a fixed set of accepted choices.

| Modules | Where to start |
| --- | --- |
| `database/db.py`, `schema.sql`, `repositories.py` | Read `connect()` to see how a transaction closes. Find the keys in `schema.sql` and follow the catalog query in `search_stations()`. |
| `database/importer.py`, `seed.py`, `data/demo/*.csv` | Follow `read_bundle()` from CSV shape checks to a Pandas DataFrame, normalized Python rows, duplicate checks, and `import_bundle()`. |
| `backend/models.py`, `catalog.py`, `fare_service.py` | See how ordered stops and exact fares become train ride options. |
| `algorithms/graph.py`, `validation.py`, `bfs.py`, `dijkstra.py`, `recommendation.py` | Read `next_legs()` first. Both searches share that function. Then follow `rank_journeys()` to see NumPy normalize the metrics. |
| `backend/journey_service.py`, `demo.py` | Trace a whole request from database snapshot to JSON metrics or reproducible console output. |
| `backend/auth.py`, `provision_admin.py`, `user_data.py` | See how sign-in, expiry, owner filters, and saved snapshots work. Use the interactive provisioning command for an administrator. |
| `backend/admin.py`, `analytics.py`, `api.py` | Follow an HTTP request through FastAPI validation to role checks, mutations, or stored-data aggregates. |
| `tests/test_backend_milestone.py` | Read the expected trip numbers and API responses. Each database fixture creates its own SQLite file. |

## Python concepts in the project

A function has inputs and outputs. For example, `direct_journeys(graph, request)` returns direct journeys and a flag for a limit. A module groups related functions. A list is an ordered collection, such as the candidate journeys. A tuple is an immutable sequence, such as a journey’s legs. A set checks membership efficiently, such as services a passenger already boarded. A dictionary maps keys to values, such as station codes to departure lists.

Pandas reads CSV fields as text so import rules can validate each value explicitly. Validation errors identify the file, row or key. NumPy scales metrics with different units into comparable penalties. BFS uses a queue to check paths with fewer boardings first. Dijkstra uses a priority queue to choose the lowest cumulative elapsed time or fare. The algorithm guide walks through these choices with the demonstration timetable.

## Accounts and API

Registration stores salted `hashlib.scrypt` hashes using the OWASP-listed parameters N=2¹⁵, r=8, p=3. A salt is a random value unique to a password hash. Login derives a new hash with that salt and compares it to the stored one. The server issues a random expiring token and stores a digest of that token. It resolves the user and role on protected requests. Personal history, preferences, and saved journeys are queried using the authenticated owner’s ID. Admin provisioning prompts for a password twice and provides no built-in administrator. [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)

```cmd
.venv\Scripts\python.exe -m backend.provision_admin
```

An API endpoint accepts a method and a path, validates a request, and returns a response. Expected exceptions become short status messages. For example, a duplicate email becomes HTTP 409. A test client calls the FastAPI app directly so tests can check behavior without starting a network server. Use `cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m pytest -q"` to run both frontend and backend tests.

The API is a loopback development service. The integrated frontend restores login on reload with a signed cookie and a server-side registry, while FastAPI still verifies the bearer token. Public hosting requires the [deployment checklist](DEPLOYMENT_GUIDE.md). Aggregate analytics describe stored local account search attempts and top synthetic recommendations.
