# ALTRAIL INDIA

**Intelligent Alternative Train Route Recommendation System**

*Intelligence Behind Every Journey.*

ALTRAIL INDIA is a third-year B.Tech mini project. It helps users plan railway journeys by finding direct trains and valid connections between trains. Users can compare estimated fare, total travel time, waiting time, and the number of train changes.

## Project status

The final Simplified Smart Edition local academic release connects a NiceGUI dashboard, a FastAPI backend and separate imported and synthetic SQLite timetables. It calculates and ranks journeys, preserves signed-in account data, and provides protected administration and analytics. The [V2.1 development report](FRONTEND_IMPROVEMENTS_V2_1.md) describes the updated password policy, budget controls, navigation, and search verification. The Simplified Smart Edition keeps five passenger navigation entries and a default-on Smart Alternative Finder, with optional filters under Advanced Options. See the [user guide](USER_GUIDE.md) and [student explanation and demo](SIMPLE_PROJECT_EXPLANATION.md).

The [passenger recommendation policy](RECOMMENDATION_POLICY.md) explains the initial 5–10 recommendation target overall, distinct train combinations, retained transfer options and release verification checks.

The latest [nationwide database upgrade report](NATIONWIDE_DATABASE_UPGRADE.md) documents the expanded station directory and timetable recovery. The imported database contains 9,887 directory stations, 4,831 searchable trains and 307 identifiable trains with unavailable schedules. The earlier [nationwide timetable coverage report](NATIONWIDE_COVERAGE.md) preserves the version-5 evaluation for comparison.

## Run the dashboard

For the first launch, double-click `SETUP_ALTRAIL_INDIA.bat` and wait for setup. Then double-click `START_ALTRAIL_INDIA.bat` to start the imported API and dashboard. Use `START_ALTRAIL_INDIA.bat -Synthetic` for the original demonstration. For manual startup, start the chosen backend first, then run this command from the project folder in Windows Command Prompt:

```cmd
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe app.py"
```

Open [the local dashboard](http://127.0.0.1:8080). The command clears the optional TLS key logging setting for the child process while leaving certificate verification enabled.

## Run the synthetic demonstration backend

From the project folder in Windows Command Prompt:

```cmd
.venv\Scripts\python.exe -m database.seed
.venv\Scripts\python.exe -m backend.demo
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m uvicorn backend.api:app --host 127.0.0.1 --port 8081"
```

For the imported timetable backend, run `python -m database.railway_import`, then `python -m uvicorn backend.api:imported_app --factory --host 127.0.0.1 --port 8081` using the environment interpreter. Set ALTRAIL_TIMETABLE_MODE=imported for the frontend. The seed initializes `data/altrail_india.db` and can be run repeatedly. The demo prints actual synthetic search results. Use the [local API docs](http://127.0.0.1:8081/docs) or read the [API contract](API_GUIDE.md), [dataset guide](DATASET_GUIDE.md), and [algorithm guide](ALGORITHM_GUIDE.md).

## Brand and website

ALTRAIL INDIA is a professional Indian travel technology brand. Its approved logo concept combines a modern train, connected railway route nodes, and an interconnected A/L monogram. The homepage is an Intelligent Dashboard with collapsible sidebar navigation and light and dark appearances.

The [design system](DESIGN_SYSTEM.md) defines the official palette, typography, and component rules.

## Requirements

| Component | Planned use |
| --- | --- |
| Python | Main programming language. Python 3.13.17 is available in this workspace. |
| pip | Install the versions listed in [requirements.txt](requirements.txt) inside the project virtual environment. |
| HTTPX2 | Sends asynchronous requests from the NiceGUI server to FastAPI. |
| NiceGUI | Build the responsive web interface using Python. |
| FastAPI | Provide the backend architecture and HTTP endpoints. |
| SQLite | Store railway data, user accounts, saved journeys, and search history. |
| Pandas and NumPy | Validate and analyze railway data and process numerical metrics. |
| Plotly | Visualize railway data and search analytics. |
| BFS, Dijkstra, and weighted scoring | Discover connections, find fast routes, and rank feasible journeys. |
| Pytest | Test data handling, route calculations, and application behavior. |
| Microsoft Edge | Verify the website in desktop and narrow browser layouts. |
| Git | Track project changes as development progresses. |

Setup commands will use `python` and `python -m pip`. The latter runs pip with the same Python interpreter used by the project. The interface will be written in NiceGUI without Streamlit, React, Vite, or manually authored HTML, CSS, or JavaScript.

## Demonstration data

**Find My Journey** sends a validated request to the local backend. **Open demo preview** shows the separate presentation fixtures. Saved journeys, history and supported preferences persist in SQLite. Login survives a page reload while the frontend is running and the session remains valid.

The primary database uses the original 10-station fixture. The optional 50-station, 100-train fixture is isolated. Read the [dataset guide](DATASET_GUIDE.md), [research results](RESEARCH_RESULTS.md), [startup guide](STARTUP_GUIDE.md), and [deployment checklist](DEPLOYMENT_GUIDE.md). The [viva guide](VIVA_GUIDE.md) summarizes the project’s core concepts.

## Imported timetable option

Use the [imported timetable guide](REAL_DATASET_GUIDE.md) to load the separately maintained snapshot and start the local imported dashboard. The source collection date is unverified. The [data-quality report](DATA_QUALITY_REPORT.md), [research results](REAL_DATASET_RESEARCH_RESULTS.md) and [railway API guide](RAILWAY_API_GUIDE.md) document the available fields, measured search limits and live integration status.

## Final team handover
Extract the ZIP and run `SETUP_ALTRAIL_INDIA.bat`, then `START_ALTRAIL_INDIA.bat`. For deployment, Shruti should follow [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and configure the process environment using [.env.example](.env.example). Use Python 3.13 and a private persistent data directory. See the [final test report](FINAL_TEST_REPORT.md), [database guide](DATABASE_GUIDE.md), [changelog](CHANGELOG.md) and [team handover](TEAM_HANDOVER.md). Public deployment has not taken place.
