"""Measure nationwide passenger searches against the imported timetable, read-only."""

from datetime import date, timedelta
from time import perf_counter
import json

from backend.models import SearchRequest
from backend.nationwide import progressive_search
from backend.nearby import usable_coordinates
from database.db import connect
from database.railway_import import TIMETABLE_DB

BASE_DAY = date(2026, 12, 19)


def timetable_case(connection, source):
    row = connection.execute("""SELECT a.station_code AS source,b.station_code AS destination,a.departure_day,d.weekday
        FROM train_stops a JOIN train_stops b ON b.train_code=a.train_code AND b.position>a.position
        JOIN service_days d ON d.train_code=a.train_code WHERE a.station_code=? AND a.departure IS NOT NULL
        AND b.arrival IS NOT NULL AND (a.arrival IS NULL OR a.arrival<>a.departure)
        AND (b.departure IS NULL OR b.arrival<>b.departure) ORDER BY a.train_code,b.position,d.weekday LIMIT 1""", (source,)).fetchone()
    if row:
        departure_date = next(BASE_DAY + timedelta(days=offset) for offset in range(7)
                              if (BASE_DAY + timedelta(days=offset-row["departure_day"])).weekday() == row["weekday"])
        return row["source"], row["destination"], departure_date, 0
    return None


def extra_cases(connection):
    stations = list(connection.execute("""SELECT p.station_code,m.state,m.latitude,m.longitude,count(DISTINCT p.train_code) AS services
        FROM train_stops p JOIN service_days d ON p.train_code=d.train_code JOIN station_metadata m ON p.station_code=m.code
        WHERE p.departure IS NOT NULL AND (p.arrival IS NULL OR p.arrival<>p.departure)
        GROUP BY p.station_code ORDER BY services,p.station_code"""))
    seen_states = set()
    cases = []
    for row in stations:
        if row["state"] and row["state"] not in seen_states and row["services"] <= 5:
            case = timetable_case(connection, row["station_code"])
            if case:
                cases.append(("Programmatic small station", case))
                seen_states.add(row["state"])
            if len(cases) == 3:
                break
    for row in stations:
        if not usable_coordinates(row["latitude"], row["longitude"]):
            case = timetable_case(connection, row["station_code"])
            if case:
                cases.append(("Programmatic station without usable coordinates", case))
                break
    unreachable = connection.execute("""SELECT s.code FROM stations s JOIN station_metadata m ON m.code=s.code
        WHERE (m.latitude IS NULL OR m.longitude IS NULL OR m.latitude=0 OR m.longitude=0) AND s.city=''
        AND NOT EXISTS (SELECT 1 FROM train_stops t JOIN service_days d ON d.train_code=t.train_code WHERE station_code=s.code)
        ORDER BY s.code LIMIT 1""").fetchone()
    if unreachable:
        cases.append(("Programmatic unroutable station", (unreachable[0], "PUNE", BASE_DAY, 1)))
    return cases


def evaluate():
    rows = []
    with connect(TIMETABLE_DB, readonly=True) as connection:
        station_points = connection.execute("SELECT latitude,longitude FROM station_metadata").fetchall()
        counts = {"usable_source_coordinates": sum(usable_coordinates(*point) for point in station_points)}
        counts["missing_or_unusable_coordinates"] = len(station_points) - counts["usable_source_coordinates"]
        counts["routable_stations"] = connection.execute("""SELECT count(DISTINCT station_code) FROM train_stops s
            WHERE (s.arrival IS NULL OR s.departure IS NULL OR s.arrival<>s.departure)
            AND EXISTS (SELECT 1 FROM service_days d WHERE d.train_code=s.train_code)""").fetchone()[0]
        fixed = [("Solapur city fallback", ("SUR", "PUNE", BASE_DAY, 1))]
        fixed += [("Regional", (s, d, BASE_DAY, 1)) for s, d in (
            ("PUNE", "CSMT"), ("JAT", "BDTS"), ("CSMT", "BBS"), ("DBRG", "GHY"),
            ("NDLS", "MAS"), ("SBC", "MAS"), ("R", "DBRG"), ("NGPB", "CSMT"),
        )]
        fixed.append(("Regional", ("PUNE", "DBG", date(2026, 12, 23), 1)))
        fixed.append(("Higher transfer bound", ("PUNE", "GHY", BASE_DAY, 2)))
        for label, (source, destination, day, changes) in [*fixed, *extra_cases(connection)]:
            request = SearchRequest(source=source, destination=destination, journey_date=day, max_changes=changes, source_city=source == "SUR")
            start = perf_counter()
            result = progressive_search(connection, request, include_empty_details=True)
            seconds = round(perf_counter() - start, 3)
            groups = result["journeys"]
            raw_count = sum(1 + len(row["transfer_variations"]) for row in groups)
            assert raw_count == result["candidate_count"]
            identities = [(tuple((leg["train_code"], leg["service_date"]) for leg in row["legs"]),
                           row["legs"][0]["source"], row["legs"][-1]["destination"]) for row in groups]
            assert len(set(identities)) == len(groups)
            for row in groups:
                assert all(a["destination"] == b["source"] for a, b in zip(row["legs"], row["legs"][1:]))
            first = groups[0] if groups else None
            record = {"case": label, "source": source, "destination": destination, "date": str(day), "max_changes": changes,
                      "seconds": seconds, "raw": raw_count, "direct": result["distinct_direct_count"],
                      "connecting": result["distinct_connecting_count"], "nearby": result["distinct_nearby_count"],
                      "max_discovered_changes": max((row["changes"] for row in groups), default=None),
                      "truncated": result["truncated"], "radius_km": result["nearby_radius_searched_km"],
                      "first_trains": [leg["train_code"] for leg in first["legs"]] if first else [],
                      "coverage_notes": result["coverage_notes"]}
            rows.append(record)
            print(json.dumps(record), flush=True)
    return {"counts": counts, "cases": rows}


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Save a new JSON report without replacing existing research files")
    args = parser.parse_args()
    report = evaluate()
    print(json.dumps(report["counts"]), flush=True)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            json.dump(report, file, indent=2)
