"""Read-only nationwide coverage checks against an imported timetable database."""

import argparse
import csv
from datetime import date, timedelta
import json
from pathlib import Path
from time import perf_counter

from backend.journey_service import imported_search
from backend.models import SearchRequest
from backend.nationwide import progressive_search
from database.db import connect
from research.verify_alternative_search import scheduled_rides, verify


REGIONAL_PAIRS = (
    ("Maharashtra", "PUNE", "CSMT"), ("Gujarat", "ADI", "BRC"), ("Rajasthan", "JU", "JP"),
    ("Delhi", "NDLS", "CNB"), ("Punjab", "ASR", "LDH"), ("Jammu And Kashmir", "JAT", "PTK"),
    ("Uttar Pradesh", "CNB", "LKO"), ("Bihar", "PNBE", "GAYA"), ("West Bengal", "HWH", "BWN"),
    ("Assam", "GHY", "DBRG"), ("Odisha", "BBS", "CTC"), ("Madhya Pradesh", "BPL", "ET"),
    ("Chhattisgarh", "R", "DURG"), ("Telangana", "SC", "KZJ"), ("Andhra Pradesh", "BZA", "RJY"),
    ("Karnataka", "SBC", "MYS"), ("Tamil Nadu", "MAS", "AJJ"), ("Kerala", "ERS", "TVC"),
    ("Jharkhand", "RNC", "TATA"), ("Goa", "MAO", "THVM"), ("Uttarakhand", "DDN", "HW"),
    ("Haryana", "UMB", "KKDE"), ("Chandigarh", "CDG", "UMB"), ("Puducherry", "PDY", "VM"),
    ("Tripura", "AGTL", "DMR"), ("Nagaland", "DMV", "LMG"), ("Arunachal Pradesh", "NHLN", "HMY"),
    ("Himachal Pradesh", "KLK", "SML"), ("Meghalaya", "MNDP", "GHY"),
    ("Manipur", "JRBM", "SCL"), ("Mizoram", "BHRB", "SCL"),
)
BASE_DATE = date(2026, 12, 21)


def coverage_rows(connection):
    return [dict(row) for row in connection.execute("""SELECT s.code,s.name,s.city,m.state,
        coalesce(p.contribution,'timetable directory') AS directory_source,
        count(DISTINCT CASE WHEN d.train_code IS NOT NULL AND (t.arrival IS NULL OR t.departure IS NULL OR t.arrival<>t.departure)
            THEN t.train_code END) AS passenger_services,
        max(CASE WHEN d.train_code IS NOT NULL AND t.departure IS NOT NULL AND (t.arrival IS NULL OR t.arrival<>t.departure) THEN 1 ELSE 0 END) AS can_board,
        max(CASE WHEN d.train_code IS NOT NULL AND t.arrival IS NOT NULL AND (t.departure IS NULL OR t.arrival<>t.departure) THEN 1 ELSE 0 END) AS can_alight
        FROM stations s LEFT JOIN station_metadata m ON m.code=s.code
        LEFT JOIN station_directory_provenance p ON p.code=s.code
        LEFT JOIN train_stops t ON t.station_code=s.code LEFT JOIN service_days d ON d.train_code=t.train_code
        GROUP BY s.code ORDER BY s.code""")]


def direct_case(connection, region, origin, destination, label):
    if connection.execute("SELECT count(*) FROM stations WHERE code IN (?,?)", (origin, destination)).fetchone()[0] != 2:
        return dict(region=region, source=origin, destination=destination, case=label, status="station absent")
    for offset in range(7):
        day = BASE_DATE + timedelta(days=offset)
        expected = {ride[0] for ride in scheduled_rides(connection, origin, day, arriving=False)
                    if ride[3] == destination and ride[5]-ride[4] <= timedelta(hours=48)}
        if not expected and offset < 6:
            continue
        request = SearchRequest(source=origin, destination=destination, journey_date=day, max_changes=0, nearby_alternatives=False)
        began = perf_counter()
        result = imported_search(connection, request)
        actual = {row["legs"][0]["train_code"] for row in result["journeys"]}
        assert actual <= expected
        if not result["truncated"]:
            assert actual == expected, (region, actual, expected)
        return {"region": region, "source": origin, "destination": destination, "case": label,
                "date": str(day), "status": "verified direct" if actual else "no direct in seven-day sample",
                "direct_count": len(actual), "train_numbers": sorted(actual), "seconds": round(perf_counter()-began, 3),
                "truncated": result["truncated"], "example": result["journeys"][0]["legs"] if actual else []}


def small_station_case(connection, region, coverage):
    choices = sorted((row for row in coverage if row["state"] == region and row["can_board"]),
                     key=lambda row: (row["passenger_services"], row["code"]))
    for row in choices[:10]:
        target = connection.execute("""SELECT b.station_code FROM train_stops a JOIN train_stops b
            ON a.train_code=b.train_code AND b.position>a.position WHERE a.station_code=?
            AND a.departure IS NOT NULL AND (a.arrival IS NULL OR a.arrival<>a.departure)
            AND b.arrival IS NOT NULL AND (b.departure IS NULL OR b.arrival<>b.departure)
            AND EXISTS (SELECT 1 FROM service_days d WHERE d.train_code=a.train_code)
            ORDER BY a.train_code,b.position LIMIT 1""", (row["code"],)).fetchone()
        if target:
            return direct_case(connection, region, row["code"], target[0], "small station")
    return {"region": region, "case": "small station", "status": "no boarding station in labelled regional directory"}


def main(path, report_path, coverage_path):
    results = []
    with connect(path, readonly=True) as connection:
        coverage = coverage_rows(connection)
        for region, origin, destination in REGIONAL_PAIRS:
            for result in (direct_case(connection, region, origin, destination, "regional pair"),
                           small_station_case(connection, region, coverage)):
                results.append(result)
                print(region, result.get("source"), result.get("destination"), result["status"], flush=True)
        for origin, destination in (("JU", "PPR"), ("R", "DURG")):
            results.append(direct_case(connection, "Recovered schedules", origin, destination, "terminal recovery"))
        connection_day = date(2026, 12, 19)
        direct, connecting, fastest = verify(connection, "R", "DBRG", connection_day)
        assert direct == 0 and connecting > 0
        route = imported_search(connection, SearchRequest(source="R", destination="DBRG", journey_date=connection_day,
                                                           max_changes=1, nearby_alternatives=False))
        result = progressive_search(connection, SearchRequest(source="NGPB", destination="CSMT", journey_date=connection_day,
                                    max_changes=1, nearby_radius_km=10), include_empty_details=True)
        nearby = next((row for row in result["journeys"] if row.get("nearby")), None)
        report = {"database": str(path), "sample_start": str(BASE_DATE), "cases": results,
                  "connecting": {"source": "R", "destination": "DBRG", "date": str(connection_day), "direct": direct,
                                 "connecting": connecting, "fastest_minutes": fastest, "legs": route["journeys"][0]["legs"]},
                  "nearby": {"source": "NGPB", "destination": "CSMT", "date": str(connection_day),
                             "direct": result["distinct_direct_count"], "connecting": result["distinct_connecting_count"],
                             "nearby": result["distinct_nearby_count"], "example": nearby},
                  "station_count": len(coverage), "routable_count": sum(row["passenger_services"] > 0 for row in coverage),
                  "integrity": connection.execute("PRAGMA integrity_check").fetchone()[0],
                  "foreign_key_violations": len(connection.execute("PRAGMA foreign_key_check").fetchall())}
    with coverage_path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=coverage[0].keys())
        writer.writeheader()
        writer.writerows(coverage)
    with report_path.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)
    print("Coverage:", report["station_count"], report["routable_count"], "verified direct cases:", sum(row["status"] == "verified direct" for row in results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--coverage", type=Path, required=True)
    args = parser.parse_args()
    main(args.database, args.report, args.coverage)
