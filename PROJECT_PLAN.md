# ALTRAIL INDIA project plan

## Brand and frontend direction

The project title is **Intelligent Alternative Train Route Recommendation System**. The official tagline is **Intelligence Behind Every Journey.** ALTRAIL Signature gives the Intelligent Dashboard a collapsible Midnight Blue sidebar, light and dark modes, and typography led by Plus Jakarta Sans and Inter. The [design system](DESIGN_SYSTEM.md) defines the full palette, logo treatment, and responsive component rules.

## Architecture

| Layer | Responsibility |
| --- | --- |
| Frontend | NiceGUI collects station, date, and filter inputs and presents journeys, comparisons, account pages, and admin views. |
| Backend | FastAPI endpoints and shared Python services validate requests, coordinate searches, and enforce permissions. NiceGUI can call the shared services in the same process. |
| Algorithms | Pure Python modules accept timetable data and return feasible journeys with calculated metrics and rankings. They can be tested independently of the browser and database. |
| Database | SQLite repositories use parameterized queries for stations, dated train runs, ordered stops, fares, users, saved journeys, and search history. |
| Data and analytics | Pandas validates and summarizes datasets, NumPy supports numerical processing, and Plotly renders charts in the dashboard. |

A search starts with a source, destination, date, and optional filters. The backend checks the inputs and reads candidate train runs. The route engine finds feasible journeys and returns their metrics. The frontend displays the recommendations and lets the user inspect or compare the results.

## Route planning

1. **Direct trains.** Find a train run with the source stop before the destination stop and a source departure on the selected date. Store or derive full date-times so overnight and multi-day trips can be calculated correctly.
2. **Connecting trains.** Use breadth-first search (BFS) to explore journeys in order of the number of train legs, within a configured change limit. Carry each candidate's arrival time so a transfer is valid only when the next departure meets the station's minimum connection time. Remaining on the same train does not count as a change.
3. **Fastest route.** Represent scheduled arrivals and departures as events. For each eligible first departure, use Dijkstra's algorithm with nonnegative ride and wait times to find the shortest feasible elapsed time. Compare those results across first departures and enforce the requested train-change and fare limits when ranking candidates. If a path constraint applies during search, preserve the attributes needed to distinguish feasible paths, such as changes used and fare accumulated.
4. **Journey metrics.** Subtract first departure from final arrival for total duration. Sum the time between legs for transfer waiting and add the estimated fares of the boarded legs. Train changes equal the number of boarded legs minus one.
5. **Recommendations.** Apply budget and maximum-change filters before choosing the cheapest, fastest, and best overall options. Weighted scoring combines fare, duration, waiting time, and changes on a common scale. Document the weights, handle metrics that are identical across all candidates, and use deterministic tie-breaking.

Normal searches use the loopback API to calculate feasible journeys against synthetic SQLite timetables. The existing demonstration preview remains separate. Saved journeys, preferences, search history, admin edits, and analytics use authenticated API requests and SQLite.

## Proposed folder structure

```text
ALTRAIL_INDIA/
├── README.md
├── AGENTS.md
├── PROJECT_PLAN.md
├── DESIGN_SYSTEM.md
├── FRONTEND_GUIDE.md
├── BACKEND_GUIDE.md
├── DATASET_GUIDE.md
├── ALGORITHM_GUIDE.md
├── API_GUIDE.md
├── FINAL_PROJECT_GUIDE.md
├── VIVA_GUIDE.md
├── DEPLOYMENT_GUIDE.md
├── requirements.txt           # Pinned direct Python dependencies
├── frontend/                  # NiceGUI pages, theme, session models, and service boundary
├── assets/
│   └── branding/              # Approved logo assets when supplied
├── app.py                     # Local NiceGUI application entry point
├── backend/                   # FastAPI, accounts, analytics, and journey services
├── database/                  # SQLite schema, repositories, seed, and CSV import
├── algorithms/                # Dated graph, BFS, Dijkstra, validation, and scoring
├── data/
│   ├── demo/                  # Synthetic CSV timetables and estimated fares
│   ├── expanded/              # Optional isolated benchmark fixture
│   └── altrail_india.db       # Local seeded database, ignored by Git
├── research/                  # Evaluation code and reproducible artifacts
└── tests/                     # Pytest tests and fixtures
```

The backend uses separate domain, database, algorithm and API modules. SQLite stores validated synthetic timetable data and account-owned data. The frontend retains its standalone demo state.

## Phase-by-phase roadmap

| Phase | Deliverable | Concepts and verification |
| --- | --- | --- |
| 1. Planning | Verify local tools and create the introduction, development instructions, and design plan. | Learn what Python, pip, and Git do. Check the workspace and review the documents against the project scope. |
| 2. Environment setup | Set up `.venv`, install and pin the direct dependencies, and initialize local Git tracking. | Learn virtual environments and pinned dependencies. Verify imports and run `pip check`. |
| 3.1. Brand and design foundations | Document ALTRAIL Signature and build shared NiceGUI theme, card, typography, action, and sidebar foundations. | Learn Python packages, shared constants, functions, and callbacks. Test imports, theme switching, component composition, and contrast. |
| 3.2. Dashboard layout | Assemble the responsive home page with sidebar navigation, a theme switch, station selectors, and a journey date field. | Learn how to compose NiceGUI components. Verify keyboard navigation and desktop and narrow layouts in Edge. |
| 3.3–3.9. Frontend milestone | Advanced planner, separate fictional results, journey details and comparison, train exploration, guest and account previews, saved journeys and history, analytics, admin sandbox, and help. | Learn dataclasses, callbacks, form validation, session isolation, filtering, and CSV parsing. |
| 4–7. Independent backend milestone | Implement validated CSV imports, timetable and route services, comparison API, account persistence, admin authorization, and stored-data aggregates. | Learn parameterized SQL, graphs, normalized scoring, password hashing, sessions and ownership. Verify with temporary databases and a repeatable synthetic demo. |
| 8. Full-stack integration and research | Connect the planner, results, comparison, accounts, railway administration and analytics. Add a Windows launcher and a reproducible research evaluation. | Trace a request from the planner through FastAPI and SQLite to ranked results. Verify local access control, persistence and responsive presentation. |
| 9. Final local academic release | Harden browser sessions, verify data integrity and permissions, expand the isolated research fixture, and prepare academic and deployment guides. | Compare bounded route enumeration with measured API and algorithm timing. Verify repeatable launcher operation and document prototype limits. |

## Future extensions

- Live railway API integration for real timetable and availability data.
- Machine-learning-based delay prediction using suitable historical data.
- Delivery of user notifications and production deployment hardening.
