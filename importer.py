"""Read and validate CSV bundles, then commit the whole bundle or none of it."""

from collections import Counter, defaultdict
import csv
from dataclasses import asdict, dataclass
from datetime import time
from io import StringIO
import json
from pathlib import Path
import re
import sqlite3

import pandas as pd

from backend.models import CLASSES
from .db import DATABASE, connect

# Only these trusted table and column names are interpolated into SQL.
FIELDS = {
    "stations": ("code", "name", "city"),
    "trains": ("code", "name"),
    "train_stops": ("train_code", "position", "station_code", "arrival", "arrival_day", "departure", "departure_day"),
    "service_days": ("train_code", "weekday"),
    "fares": ("train_code", "source", "destination", "travel_class", "amount_paise"),
}
KEYS = {
    "stations": ("code",), "trains": ("code",), "train_stops": ("train_code", "position"),
    "service_days": ("train_code", "weekday"), "fares": ("train_code", "source", "destination", "travel_class"),
}


@dataclass(frozen=True)
class ImportSummary:
    accepted: int
    rejected: int
    errors: tuple[str, ...]


def integer(value, minimum: int, maximum: int) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", str(value)) or not minimum <= int(value) <= maximum:
        raise ValueError(f"Expected a whole number from {minimum} to {maximum}.")
    return int(value)


def normalize_row(table: str, values: dict) -> dict:
    if table not in FIELDS or set(values) != set(FIELDS[table]):
        raise ValueError(f"Incorrect fields for {table}.")
    row = {field: str(value).strip() if value is not None else "" for field, value in values.items()}
    for field in ("code", "train_code", "station_code", "source", "destination"):
        if field in row:
            row[field] = row[field].upper()
            limit = 12 if field == "train_code" or (field == "code" and table == "trains") else 8
            if not re.fullmatch(rf"[A-Z0-9]{{2,{limit}}}", row[field]):
                raise ValueError(f"Invalid code in {field}.")
    for field in ("name", "city"):
        if field in row and not 1 <= len(row[field]) <= 120:
            raise ValueError(f"{field} must contain 1–120 characters.")
    if table == "train_stops":
        row["position"] = integer(row["position"], 1, 150)
        for event in ("arrival", "departure"):
            day = f"{event}_day"
            if not row[event] and not row[day]:
                row[event] = row[day] = None
            else:
                if not re.fullmatch(r"[0-9]{2}:[0-9]{2}", row[event]):
                    raise ValueError(f"{event} must use HH:MM with a matching day offset.")
                time.fromisoformat(row[event])
                row[day] = integer(row[day], 0, 3)
    if table == "service_days":
        row["weekday"] = integer(row["weekday"], 0, 6)
    if table == "fares":
        if row["travel_class"] not in CLASSES:
            raise ValueError("Unsupported travel class.")
        row["amount_paise"] = integer(row["amount_paise"], 1, 100_000_000)
    return row


def row_key(table: str, row: dict) -> tuple:
    return tuple(row[field] for field in KEYS[table])


def snapshot(connection) -> dict[str, list[dict]]:
    return {table: [dict(row) for row in connection.execute(
        f"SELECT {', '.join(fields)} FROM {table}"
    )] for table, fields in FIELDS.items()}


def validate_dataset(data: dict) -> list[str]:
    errors = []
    stations = {row["code"] for row in data["stations"]}
    trains = {row["code"] for row in data["trains"]}
    stops = defaultdict(list)
    for row in data["train_stops"]:
        stops[row["train_code"]].append(row)
        if row["station_code"] not in stations or row["train_code"] not in trains:
            errors.append(f'{row["train_code"]} stop {row["position"]} references an unknown station or train.')
    day_trains = {row["train_code"] for row in data["service_days"]}
    if day_trains - trains:
        errors.append("Operating days reference unknown trains.")
    positions = {}
    for code, rows in sorted(stops.items()):
        rows.sort(key=lambda row: row["position"])
        if (len(rows) < 2 or [row["position"] for row in rows] != list(range(1, len(rows) + 1))
                or len({row["station_code"] for row in rows}) != len(rows)):
            errors.append(f"{code} needs at least two distinct stops numbered consecutively from 1.")
        positions[code] = {row["station_code"]: row["position"] for row in rows}
        previous_departure = None
        for i, row in enumerate(rows):
            arrival = event_minute(row, "arrival")
            departure = event_minute(row, "departure")
            if i == 0:
                invalid = arrival is not None or departure is None or row["departure_day"] != 0
            else:
                invalid = arrival is None or previous_departure is None or arrival <= previous_departure
            if i == len(rows) - 1:
                invalid = invalid or departure is not None
            else:
                invalid = invalid or departure is None or (arrival is not None and departure < arrival)
            if invalid:
                errors.append(f"{code} stop {i + 1} has missing or out-of-order times or day offsets.")
            previous_departure = departure
    for row in data["fares"]:
        order = positions.get(row["train_code"], {})
        if (row["source"] not in order or row["destination"] not in order
                or order[row["source"]] >= order[row["destination"]]):
            errors.append(f'{row["train_code"]} fare {row["source"]}–{row["destination"]} lacks a forward stop pair.')
    return errors


def event_minute(row: dict, event: str) -> int | None:
    if row[event] is None:
        return None
    clock = time.fromisoformat(row[event])
    return row[f"{event}_day"] * 1440 + clock.hour * 60 + clock.minute


def read_bundle(contents: dict[str, str]) -> tuple[dict, int, list[str]]:
    rows = {table: [] for table in FIELDS}
    errors = []
    total = 0
    if set(contents) != set(FIELDS):
        return rows, 0, ["Supply the five documented CSV tables."]
    for table, fields in FIELDS.items():
        try:
            raw_rows = [row for row in csv.reader(StringIO(contents[table]), strict=True) if row]
        except csv.Error:
            errors.append(f"{table}.csv has malformed quoting.")
            continue
        total += max(0, len(raw_rows) - 1)
        if not raw_rows or tuple(raw_rows[0]) != fields:
            errors.append(f"{table}.csv must have the documented columns in order.")
            continue
        if any(len(row) != len(fields) for row in raw_rows[1:]):
            errors.append(f"{table}.csv contains a row with the wrong number of cells.")
            continue
        try:
            frame = pd.read_csv(StringIO(contents[table]), dtype="string", keep_default_na=False, index_col=False,
                                on_bad_lines="error")
        except (pd.errors.ParserError, pd.errors.EmptyDataError):
            errors.append(f"{table}.csv has malformed CSV or a missing header.")
            continue
        if tuple(frame.columns) != fields:
            errors.append(f"{table}.csv must have the documented columns in order.")
            continue
        if frame.isna().any(axis=None):
            errors.append(f"{table}.csv has missing CSV cells.")
            continue
        for line, values in enumerate(frame.to_dict("records"), 2):
            try:
                rows[table].append(normalize_row(table, values))
            except ValueError as error:
                errors.append(f"{table}.csv row {line}. {error}")
        duplicates = Counter(row_key(table, row) for row in rows[table])
        for key, count in duplicates.items():
            if count > 1:
                errors.append(f"{table}.csv has duplicate key {key}.")
    if total == 0:
        errors.append("The CSV bundle has no records.")
    return rows, total, errors


def insert_rows(connection, table: str, rows: list[dict]) -> None:
    fields = FIELDS[table]
    connection.executemany(
        f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({', '.join('?' for field in fields)})",
        [tuple(row[field] for field in fields) for row in rows],
    )


def import_bundle(contents: dict[str, str], *, path: Path = DATABASE, source: str, actor_id=None,
                  once: bool = False) -> ImportSummary:
    incoming, total, errors = read_bundle(contents)
    with connect(path, write=True) as connection:
        if once and connection.execute(
            "SELECT 1 FROM import_logs WHERE source=? AND accepted > 0 AND actor_id IS NULL", (source,)
        ).fetchone():
            return ImportSummary(0, 0, ())
        current = snapshot(connection)
        additions = {}
        for table, rows in incoming.items():
            existing = {row_key(table, row): row for row in current[table]}
            additions[table] = []
            for row in rows:
                key = row_key(table, row)
                if key not in existing:
                    additions[table].append(row)
                elif row != existing[key]:
                    errors.append(f"{table} key {key} conflicts with an existing record.")
            current[table].extend(additions[table])
        if not errors:
            errors.extend(validate_dataset(current))
            imported_codes = {row["code"] for row in incoming["trains"]}
            scheduled = {row["train_code"] for row in current["train_stops"]}
            operating = {row["train_code"] for row in current["service_days"]}
            for code in sorted(imported_codes - (scheduled & operating)):
                errors.append(f"{code} needs a timetable and at least one operating day.")
        if not errors:
            # A savepoint lets us log a rejected bundle without retaining any of its rows.
            connection.execute("SAVEPOINT railway_import")
            try:
                for table, rows in additions.items():
                    insert_rows(connection, table, rows)
                if connection.execute("PRAGMA foreign_key_check").fetchone():
                    raise sqlite3.IntegrityError
                connection.execute("RELEASE railway_import")
            except sqlite3.IntegrityError:
                connection.execute("ROLLBACK TO railway_import")
                connection.execute("RELEASE railway_import")
                errors.append("The dataset conflicts with a database constraint.")
        summary = ImportSummary(0 if errors else total, total if errors else 0, tuple(errors[:30]))
        connection.execute(
            "INSERT INTO import_logs(source, actor_id, accepted, rejected, errors_json) VALUES (?, ?, ?, ?, ?)",
            (source, actor_id, summary.accepted, summary.rejected, json.dumps(summary.errors)),
        )
        return summary


def read_directory(directory: Path) -> dict[str, str]:
    return {table: (directory / f"{table}.csv").read_text(encoding="utf-8-sig") for table in FIELDS}
