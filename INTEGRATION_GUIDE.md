# How a search moves through ALTRAIL INDIA

The NiceGUI interface runs on port 8080. FastAPI runs on port 8081 and owns the SQLite database at `data/altrail_india.db`. Both bind to the local computer. A separate demonstration preview remains available from the dashboard.

1. The Journey Planner loads station names and codes from `GET /stations`. The searchable dropdowns display the names and send the codes.
2. When the passenger clicks **Discover Routes**, Python checks that the stations differ and the date and filters are valid. The adapter converts rupees to integer paise and hours to minutes.
3. `ApiClient` sends JSON to `POST /journeys/search`. JSON represents the request as named fields and the response as a list of journey objects. The event handler uses `await` so the NiceGUI event loop can still handle other work while FastAPI responds.
4. FastAPI validates the request again and reads SQLite in a consistent transaction. The backend constructs dated train runs, checks weekday and transfer constraints, and ranks valid paths using BFS, Dijkstra, and NumPy. [Algorithm details](ALGORITHM_GUIDE.md)
5. The frontend displays the returned schedules, integer fares, elapsed and onboard durations, waiting, scores and explanations. It carries those result snapshots into the detail and comparison screens. Scores from different or unknown search cohorts are omitted.
6. If signed in, the backend saves the request and result reference to that account’s history. A saved journey copies its dated result into persistent storage, so it remains available after restarting and signing in again.

## Concepts to learn from the code

- **Functions and classes.** `search_payload()` converts one planner model to JSON-compatible fields. `ApiClient` groups the reusable HTTP operations for one page session.
- **Models and SQL.** Python data models validate field types. A parameterized SQL query supplies values separately from the SQL statement. SQLite commits rows to disk so another process can read them after restarting.
- **Authentication and authorization.** Signing in proves the user’s identity. The backend checks ownership and role for protected operations. A signed HttpOnly cookie holds an opaque browser ID, and a bounded Python registry holds the corresponding bearer token. On reload the frontend verifies the token with FastAPI before restoring access. It checks browser origins for WebSocket traffic and unsafe HTTP requests. Restarting the frontend, expiration and logout end the remembered session.
- **Pandas, NumPy and Plotly.** SQL aggregates anonymized search history by date, station and preference. Pandas turns those aggregates into tables. NumPy bins fare and duration distributions and also normalizes routing metrics. Plotly displays the series interactively.
- **Exceptions.** A connection failure becomes a helpful message in the planner. An expired session clears the page’s private state. An empty result is a successful response with zero feasible paths. Only the explicit demo preview displays presentation fixtures.
- **Integration tests.** The production adapter talks to FastAPI with an in-process HTTP transport and a temporary database. The suite exercises calculated searches, permissions, persistence across new app instances and the rendered NiceGUI planner.

## Where to read next

- [API Guide](API_GUIDE.md) for the endpoint contracts and auth, profiles, administration and analytics.
- [User Guide](USER_GUIDE.md) for planner, account and comparison workflows.
- [Startup Guide](STARTUP_GUIDE.md) for Windows launch and shutdown.
- [Research Results](RESEARCH_RESULTS.md) for the reproducible algorithm evaluation.
