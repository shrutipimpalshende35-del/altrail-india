"""Load only the boarding stations reached by an imported timetable search."""

from bisect import bisect_left
from datetime import datetime, time, timedelta
from heapq import merge
import json
from time import perf_counter

from backend.models import IST, JourneyLeg

MAX_STATIONS = 100
MAX_STATION_ROWS = 12_000
MAX_EDGES = 80_000

BOARDING_SQL = """
SELECT first.train_code, t.name, first.station_code AS source, last.station_code AS destination,
       first.departure, first.departure_day, last.arrival, last.arrival_day,
       (SELECT sum(1 << weekday) FROM service_days WHERE train_code=first.train_code) AS weekdays,
       (SELECT min(amount_paise) FROM fares f WHERE f.train_code=first.train_code
          AND f.source=first.station_code AND f.destination=last.station_code
          AND (?='Any class' OR f.travel_class=?)) AS fare
FROM train_stops first
JOIN train_stops last ON last.train_code=first.train_code AND last.position>first.position
JOIN trains t ON t.code=first.train_code
WHERE first.station_code=? AND first.departure IS NOT NULL AND last.arrival IS NOT NULL
  AND (first.arrival IS NULL OR first.departure<>first.arrival)
  AND (last.departure IS NULL OR last.departure<>last.arrival)
  AND last.station_code IN (SELECT value FROM json_each(?))
  AND EXISTS (SELECT 1 FROM service_days WHERE train_code=first.train_code)
ORDER BY
  (last.arrival_day-first.departure_day)*86400
    + unixepoch('2000-01-01 ' || last.arrival)-unixepoch('2000-01-01 ' || first.departure),
  first.train_code, last.position
LIMIT ?
"""

REVERSE_SQL = """
SELECT DISTINCT first.station_code
FROM train_stops last JOIN train_stops first
  ON first.train_code=last.train_code AND first.position<last.position
WHERE last.station_code IN (SELECT value FROM json_each(?))
  AND last.arrival IS NOT NULL AND first.departure IS NOT NULL
  AND (first.arrival IS NULL OR first.departure<>first.arrival)
  AND (last.departure IS NULL OR last.arrival<>last.departure)
  AND EXISTS (SELECT 1 FROM service_days WHERE train_code=first.train_code)
"""


def departure_key(leg):
    return leg.departure, leg.arrival, leg.train_code, leg.destination


class TimetableGraph:
    allow_unknown_fares = True

    def __init__(self, connection, request, departure_days=1, *, sources=None, destinations=None, deadline=None):
        self.connection = connection
        self.request = request
        self.start = datetime.combine(request.journey_date, time.min, IST)
        self.end = self.start + timedelta(days=departure_days, minutes=request.max_duration_minutes)
        self.outgoing = {}
        self.departures = {}
        self.ending = {}
        self.sources = frozenset(sources or (request.source,))
        self.destinations = frozenset(destinations or (request.destination,))
        self.approaches = [set(self.destinations)]
        self.truncated = False
        self.edge_count = 0
        self.build_seconds = 0.0
        self.deadline = deadline

    def time_exhausted(self):
        if self.deadline is not None and perf_counter() >= self.deadline:
            self.truncated = True
            return True
        return False

    def read_legs(self, station, destinations):
        if self.time_exhausted():
            return []
        started = perf_counter()
        travel_class = self.request.travel_class
        rows = self.connection.execute(BOARDING_SQL, (travel_class, travel_class, station, json.dumps(sorted(destinations)),
                                                      MAX_STATION_ROWS + 1)).fetchall()
        self.truncated |= len(rows) > MAX_STATION_ROWS
        legs = []
        for row in rows[:MAX_STATION_ROWS]:
            fare = row["fare"]
            if fare is None and travel_class != "Any class":
                continue
            for offset in range((self.end.date() - self.start.date()).days + 1):
                departure_day = self.start.date() + timedelta(days=offset)
                run = departure_day - timedelta(days=row["departure_day"])
                if not row["weekdays"] & (1 << run.weekday()):
                    continue
                depart = datetime.combine(departure_day, time.fromisoformat(row["departure"]), IST)
                arrive = datetime.combine(run + timedelta(days=row["arrival_day"]), time.fromisoformat(row["arrival"]), IST)
                if not self.start <= depart < arrive <= self.end or arrive - depart > timedelta(
                    minutes=self.request.max_duration_minutes
                ):
                    continue
                if self.edge_count >= MAX_EDGES:
                    self.truncated = True
                    break
                self.edge_count += 1
                legs.append(JourneyLeg(row["train_code"], row["name"], run, row["source"], row["destination"],
                                       depart, arrive, None if travel_class == "Any class" else travel_class, fare))
            if self.edge_count >= MAX_EDGES:
                break
        legs.sort(key=departure_key)
        self.build_seconds += perf_counter() - started
        return legs

    def direct_boardings(self):
        return merge(*(self.ending_legs(station) for station in sorted(self.sources)), key=departure_key)

    def ending_legs(self, station):
        if station not in self.ending:
            self.ending[station] = self.read_legs(station, self.destinations)
        return self.ending[station]

    def possible_stations(self, remaining):
        """Find stations that could reach the destination in the remaining rides."""
        started = perf_counter()
        while len(self.approaches) <= remaining:
            closer = self.approaches[-1]
            if self.time_exhausted():
                return closer
            expanded = {row[0] for row in self.connection.execute(REVERSE_SQL, (json.dumps(sorted(closer)),))}
            self.approaches.append(closer | expanded)
        self.build_seconds += perf_counter() - started
        return self.approaches[remaining]

    def boarding_options(self, station, earliest, remaining):
        if station not in self.possible_stations(remaining):
            return
        if remaining == 1:
            for leg in self.ending_legs(station):
                if leg.departure >= earliest:
                    yield leg
            return
        # Restrict the SQL query before its row cap is applied.
        yield from self.from_station(station, earliest, remaining)

    def starting_options(self, earliest, remaining):
        return merge(*(self.boarding_options(station, earliest, remaining) for station in sorted(self.sources)),
                     key=departure_key)

    def is_destination(self, station):
        return station in self.destinations

    def from_station(self, station, earliest, remaining=None):
        remaining = remaining or (self.request.max_changes + 1)
        key = station, remaining
        if key not in self.outgoing:
            if len(self.outgoing) >= MAX_STATIONS:
                self.truncated = True
                return
            legs = self.outgoing[key] = self.read_legs(station, self.possible_stations(remaining - 1))
            self.departures[key] = [leg.departure for leg in legs]
        index = bisect_left(self.departures[key], earliest)
        legs = self.outgoing[key]
        for position in range(index, len(legs)):
            yield legs[position]
