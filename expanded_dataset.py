"""Generate optional synthetic corridors, isolated from the primary database."""

import csv
from io import StringIO
from pathlib import Path

from backend.api import create_app
from database.db import DATABASE, initialize
from database.importer import FIELDS, import_bundle, read_directory
from database.seed import DEMO_DIRECTORY

EXPANDED_DIRECTORY = DATABASE.parent / "expanded"
EXPANDED_DATABASE = DATABASE.parent / "altrail_india_expanded.db"
CITY_DEMO_DATABASE = DATABASE.parent / "altrail_india_city_demo.db"
REGIONS = ("Maharashtra", "Gujarat", "Bengal", "Karnataka", "Tamil Nadu")

# Each row uses local times, explicit arrival day offsets, and estimated fares in paise.
CITY_SERVICES = (
    ("SYNC01", "Pune to Mumbai", "PUNE", "CSMT", "08:00", "11:30", 0, (3, 5), 38_000, 62_000),
    ("SYNC02", "Mumbai to Pune", "CSMT", "PUNE", "17:00", "20:30", 0, (3, 5), 39_000, 63_000),
    ("SYNC03", "Delhi to Mumbai", "NDLS", "CSMT", "06:30", "20:00", 0, (3, 6), 159_000, 240_000),
    ("SYNC04", "Pune to Nagpur", "PUNE", "NGP", "22:00", "06:00", 1, (3, 6), 55_000, 85_000),
    ("SYNC05", "Nagpur to Hyderabad", "NGP", "HYB", "07:00", "13:30", 0, (0, 4), 46_000, 76_000),
    ("SYNC06", "Mumbai to Hyderabad", "CSMT", "HYB", "12:15", "23:15", 0, (3, 5), 72_000, 112_000),
    ("SYNC07", "Hyderabad to Bengaluru", "HYB", "SBC", "14:15", "21:15", 0, (0, 4, 6), 58_000, 94_000),
    ("SYNC08", "Bengaluru to Chennai", "SBC", "MAS", "22:00", "03:15", 1, (0, 4, 6), 43_000, 69_000),
)


def station_code(region: int, stop: int) -> str:
    return f"X{region}{stop:02d}"


def build_bundle() -> dict[str, str]:
    """Return the verified fixture plus five explicitly fictional corridors."""
    base = read_directory(DEMO_DIRECTORY)
    records = {table: [] for table in FIELDS}

    def train(region, number, weekday, stops, fare):
        code = f"SYNX{region}{number:02d}"
        records["trains"].append((code, f"Synthetic {REGIONS[region - 1]} service {number:02d}"))
        records["service_days"].append((code, weekday))
        for index, (station, arrival, arrival_day, departure, departure_day) in enumerate(stops, 1):
            records["train_stops"].append((code, index, station, arrival, arrival_day, departure, departure_day))
        for boarding, stop in enumerate(stops):
            for alighting in range(boarding + 1, len(stops)):
                destination = stops[alighting]
                amount = (alighting - boarding) * fare
                records["fares"].append((code, stop[0], destination[0], "Sleeper", amount))
                records["fares"].append((code, stop[0], destination[0], "AC 3 Tier", amount + 10_000))

    for region, name in enumerate(REGIONS, 1):
        codes = [station_code(region, stop) for stop in range(1, 9)]
        records["stations"].extend((code, f"Synthetic {name} Junction {index:02d}", name)
                                   for index, code in enumerate(codes, 1))
        for index in range(4):
            hour = 8 + index
            train(region, index + 1, 0, (
                (codes[index], "", "", f"{hour:02d}:00", 0),
                (codes[index + 1], f"{hour:02d}:30", 0, "", ""),
            ), 20_000)
        # Monday's short connection leaves ten minutes after the feeder arrives.
        train(region, 5, 0, ((codes[1], "", "", "08:40", 0), (codes[4], "10:00", 0, "", "")), 10_000)
        train(region, 6, 2, ((codes[0], "", "", "08:10", 0), (codes[4], "10:50", 0, "", "")), 58_000)
        train(region, 7, 4, ((codes[5], "", "", "23:15", 0), (codes[6], "01:05", 1, "", "")), 27_000)
        for number in range(8, 19):
            hour = number - 2
            train(region, number, 1, (
                (codes[5], "", "", f"{hour:02d}:00", 0),
                (codes[6], f"{hour:02d}:22", 0, f"{hour:02d}:27", 0),
                (codes[7], f"{hour + 1:02d}:00", 0, "", ""),
            ), 9_000 + number * 100)

    for table, rows in records.items():
        output = StringIO()
        csv.writer(output, lineterminator="\n").writerows(rows)
        base[table] = base[table].rstrip() + "\n" + output.getvalue()
    return base


def seed_expanded(path: Path):
    if path.resolve() == DATABASE.resolve():
        raise ValueError("The expanded fixture must use a different database.")
    initialize(path)
    return import_bundle(build_bundle(), path=path, source="expanded synthetic dataset v1", once=True)


def expanded_app():
    report = seed_expanded(EXPANDED_DATABASE)
    if report.errors:
        raise RuntimeError("The isolated expanded timetable failed validation.")
    return create_app(EXPANDED_DATABASE)


def build_city_bundle() -> dict[str, str]:
    """Add major-city links to the existing research fixture without changing it."""
    bundle = build_bundle()
    records = {table: [] for table in FIELDS}
    records["stations"].append(("HYB", "Hyderabad Deccan", "Hyderabad"))
    for code, name, source, destination, departure, arrival, day, weekdays, sleeper, ac in CITY_SERVICES:
        records["trains"].append((code, f"Synthetic {name} service"))
        records["service_days"].extend((code, weekday) for weekday in weekdays)
        records["train_stops"].extend((
            (code, 1, source, "", "", departure, 0),
            (code, 2, destination, arrival, day, "", ""),
        ))
        records["fares"].extend((
            (code, source, destination, "Sleeper", sleeper),
            (code, source, destination, "AC 3 Tier", ac),
        ))
    for table, rows in records.items():
        output = StringIO()
        csv.writer(output, lineterminator="\n").writerows(rows)
        bundle[table] += output.getvalue()
    return bundle


def seed_city_demo(path: Path = CITY_DEMO_DATABASE):
    if path.resolve() in {DATABASE.resolve(), EXPANDED_DATABASE.resolve()}:
        raise ValueError("The city demo must use a separate database from both existing fixtures.")
    initialize(path)
    return import_bundle(build_city_bundle(), path=path, source="expanded city demonstration v1", once=True)


def city_demo_app():
    report = seed_city_demo()
    if report.errors:
        raise RuntimeError("The isolated city demonstration timetable failed validation.")
    return create_app(CITY_DEMO_DATABASE, dataset_name="Expanded city demo · Synthetic timetable")


def main():
    EXPANDED_DIRECTORY.mkdir(exist_ok=True)
    for table, contents in build_bundle().items():
        (EXPANDED_DIRECTORY / f"{table}.csv").write_text(contents, encoding="utf-8", newline="\n")
    print("Wrote five CSVs to data/expanded. The primary database was untouched.")


if __name__ == "__main__":
    main()
