# Scheduled route discovery

A dictionary maps each station to departure-sorted legs. Each leg is a priced, forward boarding-to-alighting pair on a run identified by train code and original service date. A train that visits A, B and C can have an A-to-C leg even though it stops at B. Riding that leg involves one boarding and zero changes. We require an exact positive estimated fare for the chosen pair and class. For **Any class**, each leg uses its cheapest eligible class, which can vary across a journey.

## Build the graph

1. Read trains, ordered stops, operation weekdays and exact fares as one SQLite snapshot.
2. Enumerate service dates from three days before the boarding date through the finite horizon. Apply the weekly schedule to the original service date.
3. Combine each stop’s clock time and day offset with the original service date in IST. Retain forward, positive-duration fare pairs in the horizon, with a limit of 100,000 graph edges.
4. Sort outgoing legs by departure. Binary search the index to skip departures before the passenger can board.

## BFS for fewest changes

Start with an empty path in a `deque`. Take a path from the front, and append a new path for every feasible next leg. Once a path reaches the destination, collect it and continue. The resulting complete paths are visited in order of number of legs. An explicit direct-search pass checks one-leg journeys independently.

```text
queue ← [empty path]
while queue has a path:
    take the first path
    if the path reaches the destination: collect it
    otherwise: append all feasible one-leg extensions
```

From Delhi, BFS finds the direct SYN01 in the shallowest layer. A path taking SYN02 to Vadodara reaches that station at noon. The 12:10 transfer is rejected. A 12:35 onward departure yields a one-change option. Going through both Vadodara and Surat yields a two-change option. Paths retain full service and arrival information, so arriving at the same station at a different time does not erase an alternative.

## Dijkstra for elapsed time and fare

The priority queue is a `heapq`. Instead of a station vertex alone, each state is a full, feasible path with a current station, arrival time, first departure, used runs, and cumulative fare. Extend it only with a valid next boarding. The cost is elapsed minutes from first boarding or the total fare in paise. Every extension adds nonnegative cost. A path is already stored in the heap state, so reconstruction is returning its ordered leg tuple.

```text
heap ← [(zero cost, empty path)]
while heap has a path:
    pop the lowest-cost path
    if it reaches the destination: return it
    push each feasible extension with its cumulative cost
```

The first goal removed from a complete, uncapped search minimizes the selected metric. The two Dijkstra results supplement BFS candidates. Weighted scoring is applied afterwards to those candidates. An expansion cap can prevent finding a global optimum, and the response exposes `truncated` if a search cap is reached.

## Validation, scoring and limits

- The first boarding must be on the requested IST date. Total elapsed time is capped at 48 hours and the graph extends from midnight through the day plus that duration. There are two allowed changes by default and four at most.
- Every transfer must meet the greater of the 20-minute project-wide floor and the requested minimum, normally 25 minutes. It must connect the same station. Repeated alighting stations and reboarding the same dated run are excluded.
- Onboard time is the sum of the leg durations. Waiting time is elapsed time minus onboard time. Transfer count is leg count minus one. Rides and waits across midnight use full dated timestamps.
- NumPy scales elapsed time, fare, waiting and changes to 0–1 penalties using min-max normalization. An equal-valued column contributes zero penalty. Best overall weights those penalties at 40%, 30%, 15% and 15%, then subtracts the result from 100. The score describes the current candidate set. Explicit preferences sort by their requested metric first and use weighted score, metrics, departure, and a stable journey key for ties.
- BFS keeps at most 1,000 finished routes and the searches each admit at most 50,000 states. After validation and exact-key deduplication, group by ordered train numbers and service instance dates, actual source/destination, and change count. Use the highest-ranked option in each group and preserve alternatives. The passenger interface initially displays up to ten distinct direct, connecting and nearby groups, with a target of 5–10 when enough suitable groups exist. Show More reveals further distinct groups. The underlying research result retains discovered feasible raw journeys within the search bounds.

## Progressive nationwide station search

1. Search exact stations using the selected date, duration, transfer time, fare/class handling and maximum changes. The existing search includes direct routes and one-change candidates before broader bounded BFS/Dijkstra exploration.
2. If few direct recommendations exist or city alternatives were explicitly requested, retrieve coordinates inside the 100 km bounding box (or selected smaller cap), filter by recorded passenger events, then compute Haversine straight-line distance using Earth radius 6,371.0088 km. Reject unusable coordinates. If the station lacks coordinates, use only a verified mapped city terminal group when available.
3. Iterate 10, 25, 50 and 100 km radii, adding at most four newly encountered candidates per endpoint in each stage. Search direct alternatives first and progressively permit connections when insufficient exact choices exist. Respect the selected maximum changes. Stop at five distinct useful nearby groups, the radius cap or time/search bounds. The exact search has an 18-second graph-loading budget, nearby expansion has 12 seconds within a combined 28-second graph-loading budget; cached traversal and SQL calls may add time.
4. Use the same date-aware leg validator and exact-station transfer rules at every stage. Group only identical service instances and endpoints; keep all remaining transfer permutations as details. Nearby score includes straight-line distance with a 15% weight before missing-metric renormalization; daytime departure and arrival break other equal ties. Exact recommendations precede alternatives. Unverified ground travel time and cost are omitted and clearly disclosed.
5. The coordinate bounding box uses `station_metadata_coordinates`; stop/weekday joins use existing station/train and primary-key indexes. A small 120-second cache retains up to six complete immutable timetable results, keyed by request and database file revision. Live queries are never cached with timetable data. Incomplete searches report their bounds.

With `E` dated legs, graph storage is O(E) and sorting costs O(E log E) in the worst case. For `S` generated states and `T` inspected edges, traversal additionally uses up to O(S log E) departure-index lookup work. BFS uses O(T + S) queue and edge work, and Dijkstra uses O(T + S log S) edge and heap work. These bounds treat maximum path depth as fixed. Each extension copies and checks a path bounded by five legs. Replaying accepted journeys for final validation has a separate scan cost, and sorting `C` candidates costs O(C log C). The frontier can grow exponentially with allowed depth before the configured cap.
