"""Fixed fictional journeys for previewing the interface."""

from dataclasses import dataclass
from datetime import datetime

DEMO_STATIONS = {
    "NDLS": "New Delhi (NDLS)", "CSMT": "Mumbai CSMT (CSMT)",
    "HWH": "Howrah Junction (HWH)", "MAS": "MGR Chennai Central (MAS)",
    "SBC": "KSR Bengaluru (SBC)", "PUNE": "Pune Junction (PUNE)",
}
DEMO_NOTICE = "Demonstration only. Train names, numbers, times, estimated fares and scores are fictional. This preview does not show availability."


@dataclass(frozen=True)
class Leg:
    name: str
    number: str
    source: str
    destination: str
    departure: datetime
    arrival: datetime
    fare: int | None


@dataclass(frozen=True)
class Journey:
    key: str
    legs: tuple[Leg, ...]
    score: int
    recommendation: str

    @property
    def duration(self) -> int:
        return int((self.legs[-1].arrival - self.legs[0].departure).total_seconds() / 60)

    @property
    def transfers(self) -> tuple[int, ...]:
        return tuple(
            int((next_leg.departure - leg.arrival).total_seconds() / 60)
            for leg, next_leg in zip(self.legs, self.legs[1:])
        )

    @property
    def waiting(self) -> int:
        return sum(self.transfers)

    @property
    def changes(self) -> int:
        return len(self.legs) - 1

    @property
    def fare(self) -> int | None:
        fares = [leg.fare for leg in self.legs]
        return None if None in fares else sum(fare for fare in fares if fare is not None)


def demo_leg(name, number, source, destination, departure, arrival, fare) -> Leg:
    return Leg(name, number, source, destination, datetime.fromisoformat(departure),
               datetime.fromisoformat(arrival), fare)


JOURNEYS = {
    journey.key: journey for journey in (
        Journey("direct", (
            demo_leg("Demo Western Express", "DEMO-01", "NDLS", "CSMT", "2030-02-12T07:30", "2030-02-12T21:10", 1620),
        ), 94, "Fastest · Best overall"),
        Journey("pune", (
            demo_leg("Demo Deccan Link", "DEMO-02", "NDLS", "PUNE", "2030-02-12T07:00", "2030-02-12T20:30", 910),
            demo_leg("Demo Mumbai Shuttle", "DEMO-03", "PUNE", "CSMT", "2030-02-12T21:15", "2030-02-13T00:20", 290),
        ), 87, "Lowest fare"),
        Journey("night", (
            demo_leg("Demo Night Connector", "DEMO-04", "NDLS", "PUNE", "2030-02-12T18:20", "2030-02-13T08:15", 1120),
            demo_leg("Demo Morning Link", "DEMO-05", "PUNE", "CSMT", "2030-02-13T08:35", "2030-02-13T11:30", 320),
        ), 82, "Short connection"),
        Journey("late", (
            demo_leg("Demo Coastal Express", "DEMO-06", "NDLS", "CSMT", "2030-02-12T10:30", "2030-02-13T04:05", None),
        ), 75, "Overnight direct"),
    )
}
TRAINS = tuple(leg for journey in JOURNEYS.values() for leg in journey.legs)
