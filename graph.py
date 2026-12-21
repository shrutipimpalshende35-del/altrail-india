"""Index dated boarding options by station and departure time."""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from backend.models import IST, JourneyLeg, SearchRequest, Train

MAX_EDGES = 100_000


@dataclass
class ScheduleGraph:
    outgoing: dict[str, list[JourneyLeg]]
    departures: dict[str, list[datetime]]
    truncated: bool = False

    def from_station(self, station: str, earliest: datetime):
        start = bisect_left(self.departures.get(station, ()), earliest)
        legs = self.outgoing.get(station, ())
        for index in range(start, len(legs)):
            yield legs[index]


def build_graph(trains: dict[str, Train], fares: dict, request: SearchRequest) -> ScheduleGraph:
    by_train = defaultdict(list)
    for (code, source, destination), (amount, travel_class) in sorted(fares.items()):
        by_train[code].append((source, destination, amount, travel_class))

    start = datetime.combine(request.journey_date, time.min, IST)
    end = start + timedelta(days=1, minutes=request.max_duration_minutes)
    outgoing = defaultdict(list)
    edge_count = 0
    truncated = False
    for code, train in sorted(trains.items()):
        stops = {stop.station_code: stop for stop in train.stops}
        earliest_service = request.journey_date - timedelta(days=3)
        service_count = (end.date() - earliest_service).days + 1
        for offset in range(service_count):
            service_date = earliest_service + timedelta(days=offset)
            if service_date.weekday() not in train.weekdays:
                continue
            for source, destination, amount, travel_class in by_train[code]:
                first, last = stops[source], stops[destination]
                if first.position >= last.position or first.departure is None or last.arrival is None:
                    continue
                departure = datetime.combine(service_date + timedelta(days=first.departure_day), first.departure, IST)
                arrival = datetime.combine(service_date + timedelta(days=last.arrival_day), last.arrival, IST)
                if start <= departure < arrival <= end:
                    if edge_count >= MAX_EDGES:
                        truncated = True
                        break
                    outgoing[source].append(JourneyLeg(
                        code, train.name, service_date, source, destination, departure, arrival, travel_class, amount,
                    ))
                    edge_count += 1
            if truncated:
                break
        if truncated:
            break

    for legs in outgoing.values():
        legs.sort(key=lambda leg: (leg.departure, leg.arrival, leg.train_code, leg.destination))
    return ScheduleGraph(dict(outgoing), {
        station: [leg.departure for leg in legs] for station, legs in outgoing.items()
    }, truncated)
