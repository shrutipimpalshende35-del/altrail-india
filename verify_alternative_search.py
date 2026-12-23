"""Independent direct/one-transfer enumeration for a dated timetable query."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from backend.models import IST, SearchRequest
from database.db import connect
from database.railway_import import TIMETABLE_DB


def scheduled_rides(connection, station, day, *, arriving):
    """Read the raw ordered stop pairs and independently expand service origins."""
    endpoint = "b.station_code" if arriving else "a.station_code"
    rows = connection.execute(
        f"""SELECT a.train_code, a.station_code AS source, b.station_code AS destination,
                   a.departure, a.departure_day, b.arrival, b.arrival_day, d.weekday
            FROM train_stops a JOIN train_stops b ON a.train_code=b.train_code AND a.position<b.position
            JOIN service_days d ON a.train_code=d.train_code
            WHERE {endpoint}=? AND a.departure IS NOT NULL AND b.arrival IS NOT NULL
              AND (a.arrival IS NULL OR a.arrival<>a.departure)
              AND (b.departure IS NULL OR b.departure<>b.arrival)""", (station,),
    )
    for row in rows:
        for offset in range(3 if arriving else 1):
            boarding_day = day + timedelta(days=offset)
            run = boarding_day - timedelta(days=row["departure_day"])
            if run.weekday() != row["weekday"]:
                continue
            departure = datetime.combine(boarding_day, time.fromisoformat(row["departure"]), IST)
            arrival = datetime.combine(run + timedelta(days=row["arrival_day"]), time.fromisoformat(row["arrival"]), IST)
            if departure < arrival:
                yield row["train_code"], run, row["source"], row["destination"], departure, arrival


def enumerate_one_transfer(connection, source, destination, day, *, minimum=25, duration=2880):
    """Exhaust all eligible direct and two-train combinations under these bounds."""
    direct, connecting = set(), set()
    onward = defaultdict(list)
    for ride in scheduled_rides(connection, destination, day, arriving=True):
        onward[ride[2]].append(ride)
    maximum = timedelta(minutes=duration)
    transfer = timedelta(minutes=max(20, minimum))
    for first in scheduled_rides(connection, source, day, arriving=False):
        if first[3] == destination and first[5] - first[4] <= maximum:
            direct.add((first,))
        elif first[3] != destination:
            for second in onward[first[3]]:
                if (first[:2] != second[:2] and second[4] - first[5] >= transfer
                        and second[5] - first[4] <= maximum):
                    connecting.add((first, second))
    return direct, connecting


def signature(journey):
    return tuple((leg.train_code, leg.service_date, leg.source, leg.destination, leg.departure, leg.arrival)
                 for leg in journey.legs)


def verify(connection, source, destination, day):
    from algorithms import bfs, dijkstra
    from algorithms.timetable_graph import TimetableGraph
    from backend.journey_service import imported_search

    direct, connecting = enumerate_one_transfer(connection, source, destination, day)
    request = SearchRequest(source=source, destination=destination, journey_date=day, max_changes=1)
    graph = TimetableGraph(connection, request)
    journeys, limited = bfs.find_journeys(graph, request)
    best, best_limited = dijkstra.best_journey(graph, request, criterion="elapsed")
    expected = direct | connecting
    assert not graph.truncated and not limited and not best_limited
    assert {signature(journey) for journey in journeys} == expected
    if expected:
        assert best.elapsed == min(int((ride[-1][5] - ride[0][4]).total_seconds() // 60) for ride in expected)
    outcome = imported_search(connection, request)
    assert outcome["candidate_count"] == len(expected) and not outcome["truncated"]
    return len(direct), len(connecting), best.elapsed if best else None


if __name__ == "__main__":
    with connect(TIMETABLE_DB, readonly=True) as connection:
        print("PUNE to AJNI, 2026-12-19:", verify(connection, "PUNE", "AJNI", date(2026, 12, 19)))
