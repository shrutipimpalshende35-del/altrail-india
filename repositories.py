"""Parameterized timetable queries and conversion to Python records."""

from collections import defaultdict
from datetime import time

from backend.models import Station, Train, TrainStop


def search_stations(connection, query: str = "", limit: int = 50, offset: int = 0) -> list[Station]:
    term = query.strip()
    return [Station(**dict(row)) for row in connection.execute(
        """SELECT code, name, city FROM stations
           WHERE instr(lower(code || ' ' || name || ' ' || city), lower(?)) > 0 OR ? = ''
           ORDER BY CASE WHEN code=upper(?) THEN 0 WHEN instr(lower(name), lower(?))=1 THEN 1 ELSE 2 END,
                    code LIMIT ? OFFSET ?""", (term, term, term, term, limit, offset),
    )]


def train_catalog(connection, query: str = "", limit: int = 50, station: str | None = None) -> list[dict]:
    return [dict(row) for row in connection.execute(
        """SELECT code, name FROM trains
           WHERE (instr(lower(code || ' ' || name), lower(?)) > 0 OR ? = '')
             AND (? IS NULL OR EXISTS (SELECT 1 FROM train_stops
                    WHERE train_code=trains.code AND station_code=?))
           ORDER BY code LIMIT ?""", (query.strip(), query.strip(), station, station, limit),
    )]


def read_trains(connection, code: str | None = None) -> dict[str, Train]:
    train_filter = " WHERE code=?" if code is not None else ""
    stop_filter = " WHERE train_code=?" if code is not None else ""
    params = (code,) if code is not None else ()
    trains = connection.execute(
        f"SELECT code, name FROM trains{train_filter} ORDER BY code", params
    ).fetchall()
    stops = defaultdict(list)
    for row in connection.execute(
        f"SELECT * FROM train_stops{stop_filter} ORDER BY train_code, position", params,
    ):
        stops[row["train_code"]].append(TrainStop(
            row["station_code"], row["position"],
            time.fromisoformat(row["arrival"]) if row["arrival"] else None, row["arrival_day"],
            time.fromisoformat(row["departure"]) if row["departure"] else None, row["departure_day"],
        ))
    days = defaultdict(set)
    for row in connection.execute(
        f"SELECT * FROM service_days{stop_filter}", params,
    ):
        days[row["train_code"]].add(row["weekday"])
    return {row["code"]: Train(row["code"], row["name"], tuple(stops[row["code"]]),
                               frozenset(days[row["code"]])) for row in trains}


def read_fares(connection, travel_class: str) -> dict:
    return {(row["train_code"], row["source"], row["destination"], row["travel_class"]): row["amount_paise"]
            for row in connection.execute(
                "SELECT * FROM fares WHERE ?='Any class' OR travel_class=?", (travel_class, travel_class)
            )}
