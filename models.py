"""Timetable records and validated search inputs."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from enum import StrEnum
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, model_validator

IST = timezone(timedelta(hours=5, minutes=30), "IST")
CLASSES = ("Sleeper", "AC 3 Tier", "AC 2 Tier", "AC Chair Car")
INITIAL_RECOMMENDATIONS = 10
StationCode = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{1,8}$"),
                        BeforeValidator(lambda code: code.strip().upper() if isinstance(code, str) else code)]


class RoutePreference(StrEnum):
    OVERALL = "Best overall"
    FASTEST = "Fastest route"
    CHEAPEST = "Lowest fare"
    CHANGES = "Minimum train changes"
    WAITING = "Minimum waiting time"


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source: StationCode
    destination: StationCode
    journey_date: date
    automatic_alternatives: bool | None = None
    source_city: bool = False
    destination_city: bool = False
    nearby_alternatives: bool = True
    nearby_radius_km: Literal[10, 25, 50, 100] = 100
    check_availability: bool = False
    availability_class: str = "Sleeper"
    reservation_quota: str = Field(default="GN", pattern=r"^[A-Z]{2,4}$")
    travel_class: str = "Any class"
    budget_paise: int | None = Field(default=None, gt=0, le=100_000_000, strict=True)
    max_changes: int = Field(default=2, ge=0, le=4, strict=True)
    min_transfer_minutes: int = Field(default=25, ge=0, le=720, strict=True)
    max_duration_minutes: int = Field(default=2880, ge=1, le=2880, strict=True)
    preference: RoutePreference = RoutePreference.OVERALL

    @model_validator(mode="before")
    @classmethod
    def direct_only_when_disabled(cls, values):
        if isinstance(values, dict) and values.get("automatic_alternatives") is False:
            return {**values, "source_city": False, "destination_city": False,
                    "nearby_alternatives": False, "max_changes": 0}
        return values

    @model_validator(mode="after")
    def validate_request(self):
        if self.source == self.destination:
            raise ValueError("Choose two different stations.")
        if self.travel_class not in ("Any class", *CLASSES):
            raise ValueError("Choose a supported travel class.")
        if self.availability_class not in CLASSES:
            raise ValueError("Choose a supported reservation class.")
        if not 2000 <= self.journey_date.year <= 2099:
            raise ValueError("Choose a journey date between 2000 and 2099.")
        return self


@dataclass(frozen=True)
class Station:
    code: str
    name: str
    city: str


@dataclass(frozen=True)
class TrainStop:
    station_code: str
    position: int
    arrival: time | None
    arrival_day: int | None
    departure: time | None
    departure_day: int | None


@dataclass(frozen=True)
class Train:
    code: str
    name: str
    stops: tuple[TrainStop, ...]
    weekdays: frozenset[int]


@dataclass(frozen=True)
class JourneyLeg:
    train_code: str
    train_name: str
    service_date: date
    source: str
    destination: str
    departure: datetime
    arrival: datetime
    travel_class: str | None
    fare_paise: int | None

    @property
    def service(self) -> tuple[str, date]:
        return self.train_code, self.service_date

    @property
    def onboard(self) -> int:
        return minutes(self.arrival - self.departure)


def minutes(interval: timedelta) -> int:
    return interval // timedelta(minutes=1)


@dataclass(frozen=True)
class Journey:
    legs: tuple[JourneyLeg, ...]

    @property
    def elapsed(self) -> int:
        return minutes(self.legs[-1].arrival - self.legs[0].departure)

    @property
    def onboard(self) -> int:
        return sum(leg.onboard for leg in self.legs)

    @property
    def waiting(self) -> int:
        return self.elapsed - self.onboard

    @property
    def fare_paise(self) -> int | None:
        if any(leg.fare_paise is None for leg in self.legs):
            return None
        return sum(leg.fare_paise for leg in self.legs)

    @property
    def changes(self) -> int:
        return len(self.legs) - 1

    @property
    def key(self) -> str:
        identity = [
            (leg.train_code, leg.service_date.isoformat(), leg.source, leg.destination, leg.travel_class,
             leg.departure.isoformat(), leg.arrival.isoformat(), leg.fare_paise)
            for leg in self.legs
        ]
        return sha256(repr(identity).encode()).hexdigest()


@dataclass(frozen=True)
class User:
    id: int
    name: str
    email: str
    role: str
