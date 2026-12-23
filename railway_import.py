"""Validate and import a published railway timetable snapshot."""

from collections import Counter
from datetime import datetime, time, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re

import pandas as pd

from .db import DATABASE, connect, initialize
from .station_directory import (CORROBORATION_SOURCE, DOWNLOAD as DIRECTORY_DOWNLOAD, LICENSE as DIRECTORY_LICENSE,
                                SOURCE as DIRECTORY_SOURCE, canonical_state, merge_directory)

SOURCE_URL = "https://github.com/prasenjit-27/Indian-Railway-Data"
SOURCE_DIR = DATABASE.parent / "real_railway"
TIMETABLE_DB = DATABASE.parent / "railway_timetable_nationwide.db"
STATION_DIRECTORY = DATABASE.parent / "nationwide_sources" / "IR_Stations_Merged.geojson"
WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
NORMALIZER_VERSION = 6
STATION_ALIASES = {"CSTM": "CSMT", "BCT": "MMCT"}
STATION_CITIES = {
    "PUNE": "Pune", "CSMT": "Mumbai", "MMCT": "Mumbai", "BDTS": "Mumbai",
    "DR": "Mumbai", "DDR": "Mumbai", "LTT": "Mumbai", "NDLS": "Delhi",
    "DLI": "Delhi", "NZM": "Delhi", "ANVT": "Delhi", "NGP": "Nagpur",
    "AJNI": "Nagpur", "SBC": "Bengaluru", "YPR": "Bengaluru", "SMVB": "Bengaluru",
    "MAS": "Chennai", "MS": "Chennai", "HYB": "Hyderabad", "SC": "Secunderabad",
    "KCG": "Hyderabad",
}

METADATA_SCHEMA = """
CREATE TABLE IF NOT EXISTS timetable_import (
    id INTEGER PRIMARY KEY CHECK(id=1),
    snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS station_metadata (
    code TEXT PRIMARY KEY REFERENCES stations(code),
    state TEXT, zone TEXT, address TEXT, latitude REAL, longitude REAL
);
CREATE INDEX IF NOT EXISTS station_metadata_coordinates ON station_metadata(latitude, longitude);
CREATE INDEX IF NOT EXISTS stations_city_lookup ON stations(city COLLATE NOCASE, code);
CREATE TABLE IF NOT EXISTS station_name_aliases (
    code TEXT NOT NULL REFERENCES stations(code), name TEXT NOT NULL,
    PRIMARY KEY(code, name)
);
CREATE TABLE IF NOT EXISTS station_directory_provenance (
    code TEXT PRIMARY KEY REFERENCES stations(code), contribution TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS unverified_trains (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS train_metadata (
    code TEXT PRIMARY KEY REFERENCES trains(code),
    category TEXT
);
CREATE TABLE IF NOT EXISTS train_distance (
    train_code TEXT PRIMARY KEY REFERENCES trains(code),
    distance_km REAL NOT NULL CHECK(distance_km>0)
);
CREATE TABLE IF NOT EXISTS stop_distance (
    train_code TEXT NOT NULL,
    position INTEGER NOT NULL,
    distance_km REAL NOT NULL CHECK(distance_km>=0),
    PRIMARY KEY(train_code, position),
    FOREIGN KEY(train_code, position) REFERENCES train_stops(train_code, position)
);
"""


def load_records(path):
    records = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
        raise ValueError(f"{path.name} must contain a JSON array of objects.")
    return records


def clean(value):
    return value.strip() if isinstance(value, str) else ""


def code(value):
    return clean(value).upper()


def canonical_station(value):
    station = code(value)
    return STATION_ALIASES.get(station, station)


def station_code(value):
    return re.fullmatch(r"[A-Z0-9]{1,8}", value) is not None


def coordinate(value, maximum):
    if type(value) in (int, float) and -maximum <= value <= maximum:
        return value
    return None


def distance(value):
    return value if type(value) in (int, float) and isfinite(value) and value >= 0 else None


def clock(value):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?", value):
        raise ValueError("invalid clock")
    return time.fromisoformat(value).isoformat()


def validate_route_sequence(route):
    if not isinstance(route, list) or len(route) < 2 or any(not isinstance(stop, dict) for stop in route):
        raise ValueError("missing or invalid stop list")
    positions = [stop.get("sequence") for stop in route]
    if any(type(pos) != int or pos < 1 for pos in positions) or positions != sorted(set(positions)):
        raise ValueError("invalid stop sequence")


def normalize_stops(train, number, stations):
    route = train.get("completeOrderedRoute")
    validate_route_sequence(route)
    visited = set()
    rows = []
    previous_departure = None
    previous_passenger_departure = None
    previous_pass_through = False
    for index, stop in enumerate(route, 1):
        station = canonical_station(stop.get("stationCode"))
        if station not in stations:
            raise ValueError("unknown stop station")
        if station in visited:
            raise ValueError("repeated stop station")
        visited.add(station)
        day = stop.get("journeyDay")
        if type(day) != int or not 1 <= day <= 4 or index == 1 and day != 1:
            raise ValueError("missing or unsupported journey day")
        arrival, departure = clock(stop.get("arrivalTime")), clock(stop.get("departureTime"))
        if (arrival is None) != (index == 1) or (departure is None) != (index == len(route)):
            raise ValueError("missing or unexpected arrival/departure")
        arrived = (day, arrival) if arrival is not None else None
        leaves = (day, departure) if departure is not None else None
        pass_through = arrival is not None and arrival == departure
        if arrived is not None:
            # Adjacent pass-through records can share one published minute.
            if (arrived < previous_departure or leaves and leaves < arrived
                    or arrived == previous_departure and not (pass_through or previous_pass_through)
                    or not pass_through and arrived <= previous_passenger_departure):
                raise ValueError("inconsistent event chronology")
        if leaves is not None and not pass_through:
            previous_passenger_departure = leaves
        previous_departure = leaves
        previous_pass_through = pass_through
        rows.append((number, index, station, arrival, day - 1 if arrival else None,
                     departure, day - 1 if departure else None))
    for key, index in (("source", 0), ("destination", -1)):
        terminal = train.get(key)
        if not isinstance(terminal, dict) or canonical_station(terminal.get("code")) != rows[index][2]:
            raise ValueError("terminal disagrees with ordered stops")
    return rows


def normalize_passenger_route(train, number, stations):
    """Recover a route only when all retained passenger events validate.

    Untimed points and explicitly equal arrival/departure points provide no
    verified passenger halt. The source's actual times and endpoints remain
    unchanged, and the original sequence is checked before removing points.
    """
    original = train.get("completeOrderedRoute")
    validate_route_sequence(original)
    try:
        return normalize_stops(train, number, stations), original, 0
    except ValueError as original_error:
        original_passenger_stops = [stop for stop in original
                                    if clock(stop.get("arrivalTime")) != clock(stop.get("departureTime"))]
        if len(original_passenger_stops) != len(original):
            try:
                recovered = normalize_stops({**train, "completeOrderedRoute": original_passenger_stops}, number, stations)
                return recovered, original_passenger_stops, len(original) - len(original_passenger_stops)
            except ValueError as error:
                original_error = error
        source, destination = train.get("source"), train.get("destination")
        if not isinstance(source, dict) or not isinstance(destination, dict):
            raise original_error
        source_code, destination_code = canonical_station(source.get("code")), canonical_station(destination.get("code"))
        passenger_stops = [stop for stop in original
                           if clock(stop.get("arrivalTime")) != clock(stop.get("departureTime"))
                           or (canonical_station(stop.get("stationCode")) == source_code and stop.get("departureTime") is not None)
                           or (canonical_station(stop.get("stationCode")) == destination_code and stop.get("arrivalTime") is not None)]
        # Some records contain an arrival and departure at the declared terminal.
        # Retain the published boarding/alighting event, restricting travel to the
        # explicitly declared route. Never fill in a missing terminal time.
        if len(passenger_stops) >= 2:
            first, last = passenger_stops[0], passenger_stops[-1]
            if (canonical_station(first.get("stationCode")) == source_code
                    and canonical_station(last.get("stationCode")) == destination_code
                    and first.get("departureTime") is not None and last.get("arrivalTime") is not None):
                passenger_stops = [{**first, "arrivalTime": None}, *passenger_stops[1:-1],
                                   {**last, "departureTime": None}]
        if passenger_stops == original:
            raise original_error
        recovered = normalize_stops({**train, "completeOrderedRoute": passenger_stops}, number, stations)
        return recovered, passenger_stops, len(original) - len(passenger_stops)


def normalize(directory, station_directory=None):
    stations = load_records(directory / "stations.json")
    trains = load_records(directory / "trains.json")
    counts = Counter(raw_stations=len(stations), raw_trains=len(trains))
    issues = Counter()
    examples = {}
    tables = {name: [] for name in ("stations", "station_metadata", "station_name_aliases", "station_directory_provenance", "unverified_trains", "trains", "train_metadata",
                                    "train_stops", "train_distance", "stop_distance", "service_days")}

    def report(issue, identifier):
        issues[issue] += 1
        samples = examples.setdefault(issue, [])
        if len(samples) < 8:
            samples.append(identifier)

    station_keys = pd.Series([canonical_station(row.get("code")) for row in stations], dtype="string")
    train_keys = pd.Series([clean(row.get("trainNumber")) for row in trains], dtype="string")
    for row, key, duplicate in zip(stations, station_keys, station_keys.duplicated(keep=False), strict=True):
        name = clean(row.get("name"))
        if not station_code(key) or not name:
            report("invalid station code or name", key)
            continue
        if duplicate:
            report("duplicate station code", key)
            continue
        if key != code(row.get("code")):
            counts["normalized_station_aliases"] += 1
        point = row.get("coordinates")
        point = point if isinstance(point, dict) else {}
        latitude, longitude = coordinate(point.get("latitude"), 90), coordinate(point.get("longitude"), 180)
        if latitude is None or longitude is None:
            report("coordinates missing or invalid", key)
        tables["stations"].append((key, name, clean(row.get("city")) or STATION_CITIES.get(key, "")))
        tables["station_metadata"].append((key, canonical_state(row.get("state")), clean(row.get("zone")) or None,
                                           clean(row.get("address")) or None, latitude, longitude))

    original_station_count = len(tables["stations"])
    directory_counts = None
    if station_directory:
        (tables["stations"], tables["station_metadata"], tables["station_name_aliases"],
         tables["station_directory_provenance"], directory_counts) = merge_directory(
            station_directory, tables["stations"], tables["station_metadata"], canonical_station)

    known_stations = {row[0] for row in tables["stations"]}
    for row, number, duplicate in zip(trains, train_keys, train_keys.duplicated(keep=False), strict=True):
        name = clean(row.get("trainName"))
        if not re.fullmatch(r"[0-9]{5}", number) or not name:
            report("invalid train number or name", number)
            continue
        if duplicate:
            report("duplicate train number", number)
            continue
        try:
            stops, retained_route, omitted = normalize_passenger_route(row, number, known_stations)
        except ValueError as error:
            report(str(error), number)
            tables["unverified_trains"].append((number, name, str(error)))
            continue
        if retained_route != row.get("completeOrderedRoute"):
            counts["recovered_trains"] += 1
            counts["omitted_nonpassenger_points"] += omitted
            if any(stop.get("arrivalTime") != original.get("arrivalTime") or stop.get("departureTime") != original.get("departureTime")
                   for stop in (retained_route[0], retained_route[-1])
                   for original in row["completeOrderedRoute"] if original["sequence"] == stop["sequence"]):
                counts["recovered_terminal_events"] += 1
        tables["trains"].append((number, name))
        tables["train_metadata"].append((number, clean(row.get("type")) or None))
        tables["train_stops"].extend(stops)
        total = distance(row.get("overallDistanceKm"))
        if total:
            tables["train_distance"].append((number, total))
        checkpoints = [(position, km) for position, stop in enumerate(retained_route, 1)
                       if (km := distance(stop.get("distance"))) is not None and (km > 0 or position == 1)]
        if any(first[1] > second[1] for first, second in zip(checkpoints, checkpoints[1:])):
            report("inconsistent cumulative distance", number)
        else:
            tables["stop_distance"].extend((number, position, km) for position, km in checkpoints)
        if stops[-1][4]:
            counts["overnight_trains"] += 1
        if number.startswith("0"):
            counts["train_numbers_with_leading_zero"] += 1
        days = row.get("runningDays")
        if not isinstance(days, dict) or set(days) != set(WEEKDAYS) or any(type(v) is not bool for v in days.values()):
            report("missing or invalid weekly calendar", number)
            continue
        active = [(number, index) for index, weekday in enumerate(WEEKDAYS) if days[weekday]]
        if not active:
            report("no active weekly days", number)
            continue
        tables["service_days"].extend(active)
        counts["searchable_trains"] += 1

    counts.update({name: len(rows) for name, rows in tables.items()})
    counts["rejected_stations"] = len(stations) - original_station_count
    counts["rejected_trains"] = len(trains) - len(tables["trains"])
    counts["fares"] = counts["verified_classes"] = counts["calendar_exceptions"] = 0
    report = {"counts": dict(counts), "issues": dict(issues), "examples": examples}
    if directory_counts is not None:
        report["station_directory"] = {"source": DIRECTORY_SOURCE, "download": DIRECTORY_DOWNLOAD,
                                       "license": DIRECTORY_LICENSE, "release": "r2", "collection_date": None,
                                       "identity_corroboration": CORROBORATION_SOURCE,
                                       "counts": directory_counts}
    return tables, report


def import_timetable(directory=SOURCE_DIR, path=TIMETABLE_DB, *, station_directory=None):
    if path.resolve().parent == DATABASE.parent and path.resolve() != TIMETABLE_DB:
        raise ValueError("Use the dedicated timetable database for production imports.")
    file_hashes = {name: sha256((directory / name).read_bytes()).hexdigest()
                   for name in ("stations.json", "trains.json")}
    if station_directory is None and directory.resolve() == SOURCE_DIR.resolve() and STATION_DIRECTORY.is_file():
        station_directory = STATION_DIRECTORY
    if station_directory is not None:
        file_hashes["station_directory.geojson"] = sha256(station_directory.read_bytes()).hexdigest()
    tables, report = normalize(directory, station_directory)
    if not report["counts"].get("searchable_trains"):
        raise ValueError("The snapshot contains no train with a valid route and operating weekdays.")
    revision = directory / "REVISION.txt"
    report.update(source=SOURCE_URL, license="MIT", revision=revision.read_text().strip() if revision.is_file() else None,
                  collection_date=None, imported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  file_hashes=file_hashes, normalizer_version=NORMALIZER_VERSION,
                  status="validated with documented exclusions")
    initialize(path)
    with connect(path, write=True) as connection:
        for statement in METADATA_SCHEMA.strip().rstrip(";").split(";"):
            connection.execute(statement)
        previous = connection.execute("SELECT snapshot FROM timetable_import WHERE id=1").fetchone()
        if previous:
            existing = json.loads(previous[0])
            if "station_directory.geojson" in existing["file_hashes"] and "station_directory.geojson" not in file_hashes:
                raise ValueError("The supplemental station directory is missing. Restore the source file before updating this timetable.")
            if existing["file_hashes"] == file_hashes and existing.get("normalizer_version") == NORMALIZER_VERSION:
                return existing
        if not previous and connection.execute("SELECT EXISTS(SELECT 1 FROM stations)").fetchone()[0]:
            raise ValueError("Database already contains an unmanaged timetable.")
        for table in reversed(tables):
            connection.execute(f"DELETE FROM {table}")
        columns = {
            "stations": "code,name,city", "station_metadata": "code,state,zone,address,latitude,longitude",
            "station_name_aliases": "code,name", "station_directory_provenance": "code,contribution",
            "unverified_trains": "code,name,reason",
            "trains": "code,name", "train_metadata": "code,category",
            "train_stops": "train_code,position,station_code,arrival,arrival_day,departure,departure_day",
            "train_distance": "train_code,distance_km", "stop_distance": "train_code,position,distance_km",
            "service_days": "train_code,weekday",
        }
        for table, rows in tables.items():
            names = columns[table]
            placeholders = ",".join("?" for _ in names.split(","))
            connection.executemany(f"INSERT INTO {table} ({names}) VALUES ({placeholders})", rows)
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Imported timetable failed its foreign key check.")
        connection.execute("INSERT OR REPLACE INTO timetable_import VALUES (1, ?)", (json.dumps(report),))
    return report


if __name__ == "__main__":
    print(json.dumps(import_timetable(), indent=2))
