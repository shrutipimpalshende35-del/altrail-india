# ALTRAIL INDIA viva guide

| Question | Beginner-friendly answer |
| --- | --- |
| Why Python? | The same language handles user interface code, APIs, timetable validation, algorithms, and tests. The files divide those responsibilities. |
| What is NiceGUI? | It lets Python build interactive pages. A callback runs when a visitor presses a button or changes a field. |
| What is FastAPI? | It receives requests, validates incoming data, applies permissions, and returns JSON. NiceGUI calls it asynchronously over HTTP. |
| What is SQLite? | A relational database stored in one file. SQL queries read rows and transactions commit related changes together. |
| What do primary and foreign keys do? | A primary key identifies a record. A foreign key points to another record, so a train stop cannot refer to a missing station. |
| Why parameterize SQL? | The database receives a station code as a value. The value stays separate from SQL syntax. |
| Where is Pandas used? | It loads CSV records and converts aggregate results into DataFrames for chart preparation. |
| Where is NumPy used? | It scales route metrics to comparable penalties and groups numerical fares and durations into chart bins. |
| What does Plotly show? | Interactive route comparisons, stored application analytics and synthetic benchmark charts. |
| How does BFS help? | It uses a queue to explore paths by number of boardings. One train through intermediate stops still counts as one ride. |
| How does Dijkstra help? | A priority queue expands the lowest-cost dated path. Time and fare remain nonnegative as new rides are appended. |
| What is a weighted recommendation? | It combines normalized duration, fare, waiting time and changes with documented weights. An explicit fastest or cheapest preference sorts by that metric first. |
| What makes a transfer feasible? | The next ride must depart from the same station after the previous ride arrives and after the required waiting floor. Weekdays, time bounds and other constraints also apply. |
| Why carry the original service date? | A Tuesday boarding can belong to a train that began its run on Monday. The original date determines the operating weekday. |
| How are passwords protected? | The server stores a salted scrypt hash and verifies the submitted password against it. The browser receives a signed session ID, while the frontend keeps the API token in server memory. |
| Authentication versus authorization? | Authentication confirms identity. Authorization decides whether that identity owns a record or has the administrator role. |
| What does an API request look like? | The planner sends station codes, a date, class, and filters as JSON. The response returns journey legs, scores, estimates and coverage flags. |
| What is an integration test? | It checks collaborating layers. This project has tests that talk from the production client to FastAPI and a temporary SQLite database. |
| What do benchmark percentiles mean? | A P95 is the value below which approximately 95% of the measured repetitions fall. It describes this test workload and setup. |
| What are the major limitations? | The imported railway data is historical, research benchmarks are synthetic, searches are bounded, and the prototype provides no live availability or ticket booking. |

For implementation examples, see the [integration guide](INTEGRATION_GUIDE.md), [algorithm guide](ALGORITHM_GUIDE.md), and [final project overview](FINAL_PROJECT_GUIDE.md).

## Complete viva and demonstration
[SIMPLE_PROJECT_EXPLANATION.md](SIMPLE_PROJECT_EXPLANATION.md) includes 25 short viva answers and the five-minute demonstration script. [DATABASE_GUIDE.md](DATABASE_GUIDE.md) provides the verified imported counts.
