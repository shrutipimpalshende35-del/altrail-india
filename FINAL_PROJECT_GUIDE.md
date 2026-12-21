# ALTRAIL INDIA final academic project guide

**Intelligent Alternative Train Route Recommendation System**  
*Intelligence Behind Every Journey.*

## Problem and objective

A passenger may find no direct service or may need to trade journey time against an estimated fare. Checking connections manually is difficult because times, operating days, transfers and day rollovers all matter. ALTRAIL INDIA evaluates feasible direct and connecting journeys from a timetable and ranks them by the passenger’s priorities.

The previous milestones first provided a standalone NiceGUI preview and then a separate FastAPI engine. The release connects both while keeping a visibly separate preview. The default mode uses a licensed historical imported timetable. The separate synthetic mode is used for controlled demonstrations and benchmark experiments. Neither establishes live operation or seat availability.

## Technology and architecture

Python 3.13 implements the UI, API and algorithms. NiceGUI presents the dashboard. FastAPI validates requests and enforces permissions. SQLite persists railway records and account data. Pandas validates CSVs and prepares analytics series, NumPy normalizes route metrics and bins distributions, and Plotly renders charts. Pytest exercises the components and their integration.

```mermaid
flowchart LR
    Browser["Passenger or administrator"] --> UI["NiceGUI · 8080"]
    UI --> Sessions["Server-side browser session registry"]
    UI --> API["FastAPI · 8081"]
    API --> SQLite["SQLite · accounts and synthetic data"]
    API --> Timetable["SQLite · imported historical timetable"]
    API --> Engine["Dated graph · BFS · Dijkstra · scoring"]
    UI --> Charts["Plotly · usage and comparison"]
    CSV["Synthetic CSVs"] --> Validate["Pandas and validation"]
    Validate --> SQLite
    Benchmark["Expansion and evaluation"] --> Isolated["Separate temporary SQLite databases"]
```

## Search workflow

```mermaid
sequenceDiagram
    actor Passenger
    participant UI as NiceGUI
    participant API as FastAPI
    participant DB as SQLite
    participant Engine as Routing engine
    Passenger->>UI: Choose stations, date and filters
    UI->>API: POST /journeys/search
    API->>DB: Read stops, operating days and exact fares
    API->>Engine: Construct dated legs and validate paths
    Engine-->>API: Ranked journeys and coverage flags
    opt Authenticated search
        API->>DB: Record account-owned history
    end
    API-->>UI: Journey models and dataset notice
    UI-->>Passenger: Results, timeline and comparison
```

## Database relationships

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : owns
    USERS ||--o{ SEARCH_HISTORY : owns
    USERS ||--o{ SAVED_JOURNEYS : owns
    USERS ||--o| USER_PREFERENCES : has
    USERS o|--o{ IMPORT_LOGS : may_create
    TRAINS ||--o{ TRAIN_STOPS : serves
    STATIONS ||--o{ TRAIN_STOPS : hosts
    TRAINS ||--o{ SERVICE_DAYS : runs_on
    TRAIN_STOPS ||--o{ FARES : boarding_stop
    TRAIN_STOPS ||--o{ FARES : alighting_stop
```

Fares reference forward boarding and alighting positions through their train and station keys. Saved journeys retain snapshots, so correcting a timetable does not rewrite what the user saved. CSV imports validate the full bundle and commit as one transaction. Privileged edits require an administrator role on the backend.

## Algorithms and verified functionality

BFS explores valid paths in increasing numbers of boarded trains. Dijkstra uses a priority queue over dated paths to find the lowest elapsed time or fare within the supported constraints. The combined recommendation normalizes duration, fare, waiting time and changes before ranking. A single ride through multiple stops counts as one boarding. The engine applies a 20-minute transfer floor, at most 48 elapsed hours, and at most four changes. Search cap flags qualify coverage. [Algorithm guide](ALGORITHM_GUIDE.md)

The application supports station selection, class and budget filters, details, comparison, registration and login, owned saved journeys and history, protected timetable administration, and aggregate analytics. A signed browser cookie supports reload within the running frontend. The API verifies each privileged request against its own expiring bearer session. [Integration guide](INTEGRATION_GUIDE.md)

The final evaluation compares direct search, BFS, Dijkstra, combined ranking and complete in-process API response time across the original and expanded synthetic fixtures. Timings, success, validity, and bounded reference coverage are recorded with the measured data. [Research results](RESEARCH_RESULTS.md)

## Advantages, limitations and future scope

The project brings route constraints, readable explanations and independently testable algorithms into one local app. The documented fixture makes results reproducible. Verified fare records are unavailable in the imported timetable. Weekly calendars exclude date-specific disruptions. The controlled synthetic evaluation measures algorithm behavior on its fixtures. The registry is single-process and login is required again after a frontend restart. SQLite suits the academic workload. A production release would need trusted data feeds, public deployment hardening and a workload review. [Deployment guide](DEPLOYMENT_GUIDE.md)

The release demonstrates the full path from station selection to a defensible recommendation using separate historical and synthetic datasets with clear provenance.

## Final passenger workflow and deployment
The five navigation items are Dashboard, Plan Journey, Explore Trains, Saved Journeys and Help & About. Search results and comparison open during planning. Settings and history are reached from the account menu, and administration and analytics require authorized role access. The Smart Alternative Finder is enabled by default, with all optional filters under Advanced Options. A passenger can switch the finder off for exact-station direct searches. Cards show up to ten distinct recommendations initially, with a rule-based explanation and expandable timeline. The data counts and dated cases are in [DATABASE_GUIDE.md](DATABASE_GUIDE.md), and deployment instructions are in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).
