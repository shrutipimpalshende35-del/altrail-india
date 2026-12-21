# ALTRAIL INDIA — Simplified Smart Edition

**Intelligent Alternative Train Route Recommendation System**

*Intelligence Behind Every Journey.*

## Introduction and problem statement

ALTRAIL INDIA is a third-year engineering mini project that helps a passenger find a railway journey. A direct train is sometimes unavailable on the chosen date. Checking separate train timetables manually takes time and can produce an impossible transfer. Our system searches recorded schedules, checks the connection timings and presents useful journey choices.

## Objectives

- Find direct trains for a selected source, destination and date.
- Discover suitable connecting journeys when direct choices are insufficient.
- Consider verified city mappings and recorded nearby station coordinates where useful.
- Compare travel duration, train changes, waiting time and reliable fare information when available.
- Explain each recommendation in simple language and show the journey as a timeline.

## Unique features

The **Smart Alternative Finder** is enabled by default. A passenger enters three basic details and presses Find My Journey. The engine checks direct trains first. With the default overall preference, five or more suitable direct options are sufficient. Otherwise it checks connecting journeys and, when necessary, eligible city terminals and nearby stations. Advanced Options allows the passenger to control the scope, preference, budget, class, transfer limits and geographic radius. Turning the finder off restricts the search to direct trains at the chosen stations.

The results show up to ten relevant distinct journeys initially. A card can carry more than one recommendation label, such as Best Overall and Minimum Transfers. Show More Journeys reveals additional distinct journeys. Each card includes Why This Journey and a collapsible timeline. Guests can explore and compare routes. Signing in enables persistent saved journeys and preferences.

## Simple architecture

```text
Passenger using Microsoft Edge
              |
     NiceGUI frontend (Python)
              |
       FastAPI backend
              |
  SQLite timetable + graph algorithms
              |
   Feasibility checks and ranking
              |
     Recommended journeys
```

The account database and imported railway timetable use separate SQLite files. This lets the team update railway data while preserving accounts and personal records.

## Frontend

NiceGUI creates the dashboard, station search, date picker, checkboxes, cards and timelines in Python. A planner options object stores the user's choices. When the passenger searches, the frontend sends those choices to FastAPI. The sidebar contains Dashboard, Plan Journey, Explore Trains, Saved Journeys and Help & About. Settings and authorized administrative tools are reached from the account page. The ALTRAIL Signature colours, banner, railway illustration and light/dark modes are retained.

## Backend

FastAPI validates the search request and reads the relevant timetable records. The backend enforces station order, operating days, travel dates, transfer time and maximum journey duration. It sends the calculated journeys and their metrics to NiceGUI. Authentication and authorization are enforced in backend endpoints. Passwords are stored as salted scrypt hashes. Local academic registration allows six characters. Production and administrative registration require at least twelve characters.

## Database

SQLite contains tables for stations, trains, ordered stops and operating weekdays. Each train has a unique number stored as text, so leading zeroes are preserved. A journey can begin or end at an intermediate passenger stop when the remaining events validate. Indexes help the program retrieve relevant stops efficiently. The current imported data contains 9,887 station directory codes, 4,831 searchable trains, 247,082 stop records and 30,343 weekday records. 7,360 stations have searchable services and 9,707 have usable recorded coordinates. The schedules come from an openly licensed historical community snapshot. Source details and limits are listed in Help & About and [the nationwide upgrade report](NATIONWIDE_DATABASE_UPGRADE.md).

## BFS (Breadth-first search)

BFS uses a queue. It starts at the departure station and explores feasible train rides. Each additional ride can introduce one train change. The system stores the full dated path, because arriving at the same station at different times can lead to different valid connections. A connection is accepted only when the next train departs after the applicable minimum transfer interval. BFS is useful for finding alternative combinations of trains.

## Dijkstra's algorithm

Dijkstra uses a priority queue (a min-heap). The program expands the journey with the lowest current cost first. The adapted algorithm works with dated railway legs and can seek minimum elapsed duration or minimum known fare within the explored network. The implementation uses bounded path search, so it reports when search limits may have excluded other routes.

## Weighted recommendations

Every validated journey has a duration, waiting time, number of changes and fare when known. NumPy scales comparable criteria to the same numerical range. The exact-station model uses weights of 0.40 for duration, 0.30 for fare, 0.15 for waiting and 0.15 for changes. Missing fare values are excluded from the comparable score and the remaining weights are adjusted. Nearby ranking can also consider recorded straight-line distance. The recommendation score describes the discovered candidate set. Why This Journey explains the actual measured duration, changes, waiting time and available information.

## Complete working process

1. Choose the source, destination and journey date.
2. Keep Smart Alternative Finder enabled for automatic alternatives, or switch it off for direct-only search.
3. The backend finds direct trains and checks stop order and the original train operating date.
4. When more choices are needed, BFS explores connecting trains and Dijkstra seeks suitable cost-based candidates.
5. The engine may check mapped city terminals and nearby stations according to the selected controls.
6. It validates, removes duplicates, groups matching train combinations and ranks journeys.
7. The frontend displays recommendation labels, explanations and dated timelines.
8. The passenger can compare routes as a guest or sign in to save a journey.

## Advantages and limitations

The project reduces manual timetable checking, gives passengers clear connecting options and demonstrates Python, SQL, graphs and multi-criteria decision making. It can explain its recommendations using calculated information. The dataset is historical and incomplete. Current fares, confirmed seats, PNR and cancellations are unavailable without authorized railway access. Nearby distance is a geographic estimate, so ground travel requires separate arrangements. Search bounds can omit valid journeys. No trained ML model is required.

## 25 viva questions and short answers

| Question | Short answer |
| --- | --- |
| 1. What problem does ALTRAIL INDIA solve? | It helps find feasible direct and alternative connecting train journeys from recorded timetables. |
| 2. What is the main unique feature? | Smart Alternative Finder automatically checks direct trains and eligible alternatives. |
| 3. Why Python? | It supports UI callbacks, validation, data processing and algorithms in one language. |
| 4. What is NiceGUI? | A Python framework for building browser interfaces using components. |
| 5. What is FastAPI? | A Python framework for validated HTTP endpoints. |
| 6. Why SQLite? | It is a lightweight relational database that works locally without a separate database server. |
| 7. Why separate account and timetable databases? | Railway updates can preserve private account and history records. |
| 8. What is a graph? | A representation using vertices and edges. Stations are vertices and feasible train rides are edges. |
| 9. What is BFS? | Breadth-first search expands paths using a first-in, first-out queue. |
| 10. What is Dijkstra's algorithm? | It expands the lowest-cost candidate first using a priority queue. |
| 11. What makes this a schedule-aware graph? | Each ride has dated departure and arrival events and operating weekdays. |
| 12. What is a transfer? | A passenger leaves one train and boards another at the same interchange station. |
| 13. How is waiting time calculated? | Next train departure minus the previous train arrival. |
| 14. How is journey duration calculated? | Final arrival time minus the first boarding departure time. |
| 15. How are overnight trains handled? | The timetable day offset is combined with the train service-start date. |
| 16. What is min-max normalization? | It converts different metric ranges into a common numerical scale. |
| 17. Why use weighted scoring? | It compares several travel criteria according to their importance. |
| 18. What happens when a fare is unknown? | The fare criterion is excluded if it cannot be compared, and other weights are adjusted. |
| 19. How are nearby stations found? | The system uses recorded coordinates and Haversine straight-line distance. |
| 20. How do you remove duplicates? | It removes identical paths and groups identical dated train combinations, retaining valid variations. |
| 21. How are user accounts protected? | Passwords are salted and hashed, SQL inputs are parameterized, and permissions are checked on the server. |
| 22. Why is login optional? | Search, explore and comparison do not require an account. Persistent saved journeys and preferences do. |
| 23. What are Pandas and NumPy used for? | Pandas supports imported data validation and research analysis. NumPy handles ranking calculations. |
| 24. What is Plotly used for? | Railway network illustrations, route maps and comparison or administrative charts. |
| 25. Is this live IRCTC data? | The planner uses a licensed historical timetable. Live information requires authorized integration. |

## Five-minute project demonstration

| Time | Demonstration |
| --- | --- |
| 0:00–0:45 | Introduce the problem and show the premium ALTRAIL INDIA dashboard and five sidebar options. |
| 0:45–1:45 | Select Pune Junction (PUNE) and Mumbai CSMT (CSMT), choose a supported date and click Find My Journey. Show direct train cards and Why This Journey. |
| 1:45–2:45 | Use Try verified journey in Advanced Options or the empty result page. Explain a checked connecting route and transfer wait. Show the same-station transfer and overnight dates. |
| 2:45–3:30 | Open Advanced Options, demonstrate independent city and nearby choices, then switch the main finder off to explain direct-only searching. |
| 3:30–4:15 | Compare suitable journeys as a guest, then explain sign-in for saved journeys. |
| 4:15–5:00 | Open Help & About. Explain the data source, SQLite, BFS, Dijkstra, weighted scoring and limitations. |

Use current locally supported test dates for the demonstration. Historical snapshot values require confirmation before real travel.

## Final handover
The deployment package uses Python 3.13, two loopback processes, SQLite and a reverse HTTPS proxy when hosted. Shruti can rehearse the exact local demo with `SETUP_ALTRAIL_INDIA.bat` and `START_ALTRAIL_INDIA.bat`. See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and [FINAL_TEST_REPORT.md](FINAL_TEST_REPORT.md). No public hosting or live railway service is part of the current academic release.
