"""Exercise imported routes using controlled rows in the published JSON schema."""

import json
from datetime import date, datetime

from fastapi.testclient import TestClient
import pytest

from backend.api import create_app
from backend.auth import register
from database.db import connect
from backend.journey_service import verified_example
from backend.models import IST, JourneyLeg, SearchRequest
from algorithms import dijkstra
from algorithms.graph import ScheduleGraph
from research.verify_alternative_search import verify
from database.railway_import import WEEKDAYS, import_timetable
from database.seed import seed


def station(code):
    return {"code": code, "name": code, "coordinates": {"latitude": 17, "longitude": 75}}


def train(number, source, target, depart, arrive, *, day=1, weekday="MON"):
    return {
        "trainNumber": number, "trainName": f"Fixture {number}", "type": "Exp",
        "source": {"code": source}, "destination": {"code": target},
        "runningDays": {name: name == weekday for name in WEEKDAYS},
        "completeOrderedRoute": [
            {"sequence": 1, "stationCode": source, "arrivalTime": None, "departureTime": depart, "journeyDay": 1},
            {"sequence": 2, "stationCode": target, "arrivalTime": arrive, "departureTime": None, "journeyDay": day},
        ],
    }


@pytest.fixture
def snapshot(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    timetable = tmp_path / "timetable.db"
    primary = tmp_path / "primary.db"
    seed(primary)
    stations = [station(key) for key in ("PUNE", "CSTM", "MMCT", "NGP", "NDLS", "XX-JCT")]
    passing = train("00128", "PUNE", "NDLS", "05:00", "08:00")
    passing["completeOrderedRoute"].insert(1, {
        "sequence": 2, "stationCode": "CSTM", "arrivalTime": "06:00", "departureTime": "06:00", "journeyDay": 1,
    })
    passing["completeOrderedRoute"][-1]["sequence"] = 3
    passing["completeOrderedRoute"].insert(2, {
        "sequence": 3, "stationCode": "MMCT", "arrivalTime": "06:00", "departureTime": "06:00", "journeyDay": 1,
    })
    passing["completeOrderedRoute"][-1]["sequence"] = 4
    trains = [
        train("00123", "PUNE", "CSTM", "23:00", "01:00", day=2),
        train("00124", "CSTM", "NGP", "01:30", "04:30", weekday="TUE"),
        train("00125", "CSTM", "NGP", "01:10", "04:00", weekday="TUE"),
        train("00126", "PUNE", "NDLS", "08:00", "07:00"),
        train("00127", "PUNE", "NDLS", "08:00", "09:00", weekday=None),
        passing,
    ]
    trains[4]["runningDays"] = {"MON": True}
    trains[0]["overallDistanceKm"] = 195
    trains[0]["completeOrderedRoute"][0]["distance"] = 0
    (source / "stations.json").write_text(json.dumps(stations))
    (source / "trains.json").write_text(json.dumps(trains))
    report = import_timetable(source, timetable)
    return source, timetable, primary, report


def search(client, source, destination, **options):
    response = client.post("/journeys/search", json={"source": source, "destination": destination,
                           "journey_date": "2030-02-11", **options})
    assert response.status_code == 200
    return response.json()


def test_repeatable_import_preserves_identifiers_and_unknown_weekdays(snapshot):
    directory, timetable, primary, report = snapshot
    assert report["counts"]["rejected_stations"] == report["counts"]["rejected_trains"] == 1
    assert report["issues"]["missing or invalid weekly calendar"] == 1
    assert import_timetable(directory, timetable) == report
    with connect(timetable, readonly=True) as connection:
        assert connection.execute("SELECT count(*) FROM service_days WHERE train_code='00127'").fetchone()[0] == 0
        assert connection.execute("SELECT name FROM stations WHERE code='CSMT'").fetchone()[0] == "CSTM"
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not connection.execute("PRAGMA foreign_key_check").fetchall()
    with connect(primary, readonly=True) as connection:
        assert connection.execute("SELECT count(*) FROM trains").fetchone()[0] == 10


def test_imported_connections_unknown_fares_and_official_links(snapshot):
    _, timetable, primary, _ = snapshot
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        health = client.get("/health").json()
        assert health["dataset_mode"] == "imported" and health["has_verified_fares"] is False
        train = client.get("/trains/00123/schedule").json()["train"]
        assert train["category"] == "Exp" and train["distance_km"] == 195
        assert train["stops"][0]["latitude"] == 17 and train["stops"][0]["distance_km"] == 0
        assert train["stops"][1]["distance_km"] is None
        original = search(client, "PUNE", "CSMT")
        row, = original["journeys"]
        assert row["legs"][0]["train_code"] == "00123" and row["fare_paise"] is None
        assert row["legs"][0]["arrival"].startswith("2030-02-12")
        assert row["legs"][0]["operating_weekdays"] == [0]
        limited = search(client, "PUNE", "CSMT", budget_paise=10000)
        assert limited["direct_count"] == 1 and limited["connecting_count"] == 0
        assert limited["journeys"][0]["fare_paise"] is None
        assert limited["journeys"][0]["budget_status"] == "unconfirmed"
        assert original["journeys"][0]["budget_status"] is None
        combined = search(client, "PUNE", "NGP")["journeys"]
        assert [[leg["train_code"] for leg in row["legs"]] for row in combined] == [["00123", "00124"]]
        assert combined[0]["waiting_minutes"] == 30
        assert not search(client, "PUNE", "NGP", min_transfer_minutes=31)["journeys"]
        blocked = search(client, "PUNE", "CSMT", budget_paise=10000, travel_class="Sleeper")
        assert "verified fare" in blocked["empty_search"]["explanation"]
        assert blocked["empty_search"]["fare_filters_unavailable"] is True
        retry = client.post("/journeys/search", json={
            **blocked["request"], "budget_paise": None, "travel_class": "Any class",
        }).json()
        assert retry["journeys"] == original["journeys"]
        assert retry["request"]["journey_date"] == blocked["request"]["journey_date"]
        alternative = search(client, "PUNE", "CSMT", journey_date="2030-02-10")
        assert alternative["empty_search"]["alternative_dates"] == ["2030-02-11"]
        assert alternative["empty_search"]["fare_filters_unavailable"] is False
        assert client.get("/railway/live").json()["available"] is False


def test_imported_catalogue_search_and_database_failure(snapshot):
    _, timetable, primary, _ = snapshot
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        assert [row["code"] for row in client.get("/stations", params={"q": "CSMT"}).json()] == ["CSMT"]
        old_code = client.get("/stations", params={"q": "CSTM"}).json()
        assert [(row["code"], row["city"]) for row in old_code] == [("CSMT", "Mumbai")]
        for term in ("00123", "Fixture 00123"):
            result = client.get("/trains", params={"q": term}).json()["trains"]
            assert [row["code"] for row in result] == ["00123"]
        station_trains = client.get("/trains", params={"station": "CSTM"}).json()["trains"]
        assert {row["code"] for row in station_trains} == {"00123", "00124", "00125"}
        timetable.rename(timetable.with_suffix(".offline"))
        assert client.get("/stations").status_code == 503
        assert client.get("/trains").status_code == 503
        assert client.get("/health").status_code == 503
        assert not timetable.exists()


def test_imported_transfer_variations_are_ranked_and_remain_comparable(snapshot):
    source, timetable, primary, _ = snapshot
    trains_file = source / "trains.json"
    trains = json.loads(trains_file.read_text())
    first = train("00130", "PUNE", "MMCT", "08:00", "10:30")
    second = train("00131", "CSTM", "NGP", "09:40", "14:00")
    for item, station_code, arrival, departure in (
        (first, "CSTM", "09:00", "09:05"), (second, "MMCT", "11:00", "11:05"),
    ):
        item["completeOrderedRoute"].insert(1, {"sequence": 2, "stationCode": station_code,
            "arrivalTime": arrival, "departureTime": departure, "journeyDay": 1})
        item["completeOrderedRoute"][-1]["sequence"] = 3
    trains_file.write_text(json.dumps([*trains, first, second]))
    import_timetable(source, timetable)
    account = register(primary, "Fixture Passenger", "variant@example.test", "Fixture password")
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        session = client.post("/auth/login", json={"email": account.email, "password": "Fixture password"}).json()
        client.headers["Authorization"] = f"Bearer {session['access_token']}"
        result = search(client, "PUNE", "NGP", max_changes=1, preference="Minimum waiting time")
        groups = [row for row in result["journeys"] if [leg["train_code"] for leg in row["legs"]] == ["00130", "00131"]]
        representative, = groups
        assert representative["legs"][0]["destination"] == "MMCT"
        variation, = representative["transfer_variations"]
        assert variation["legs"][0]["destination"] == "CSMT"
        assert variation["legs"][0]["operating_weekdays"] == [0]
        assert variation["legs"][0]["intermediate_stations"] == []
        assert sum(1 + len(row["transfer_variations"]) for row in result["journeys"]) == result["candidate_count"]
        keys = [representative["key"], variation["key"]]
        compared = client.post("/journeys/compare", json={"request": result["request"], "keys": keys})
        assert compared.status_code == 200
        assert [row["key"] for row in compared.json()["journeys"]] == keys
        assert client.post("/saved", json={"history_id": result["history_id"], "journey_key": variation["key"]}).status_code == 201
        assert client.get("/saved").json()[0]["snapshot"]["key"] == variation["key"]


def test_direct_trains_survive_connecting_candidate_limit(snapshot, monkeypatch):
    source, timetable, primary, _ = snapshot
    train_file = source / "trains.json"
    trains = json.loads(train_file.read_text())
    trains.append(train("00129", "PUNE", "CSTM", "08:00", "12:00"))
    train_file.write_text(json.dumps(trains))
    import_timetable(source, timetable)
    monkeypatch.setattr("backend.journey_service.MAX_CANDIDATES", 1)
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        result = search(client, "PUNE", "CSMT", max_changes=0, nearby_alternatives=False)
        assert {row["legs"][0]["train_code"] for row in result["journeys"]} == {"00123", "00129"}


def test_nationwide_import_recovers_passenger_stops_without_guessing_times(snapshot):
    source, timetable, primary, _ = snapshot
    station_file = source / "stations.json"
    stations = json.loads(station_file.read_text())
    station_file.write_text(json.dumps([*stations, {**station("G"), "name": "Gondia Junction"}]))
    train_file = source / "trains.json"
    trains = json.loads(train_file.read_text())
    recovered = train("00200", "PUNE", "G", "08:00", "12:00")
    origin, destination = recovered["completeOrderedRoute"]
    recovered["completeOrderedRoute"] = [
        {"stationCode": "XX-JCT", "arrivalTime": None, "departureTime": None, "journeyDay": 1},
        origin,
        {"stationCode": "CSTM", "arrivalTime": "08:30", "departureTime": "08:30", "journeyDay": 1},
        {"stationCode": "NGP", "arrivalTime": "10:00", "departureTime": "10:05", "journeyDay": 1},
        {"stationCode": "CSTM", "arrivalTime": "11:00", "departureTime": "11:00", "journeyDay": 1},
        destination,
    ]
    invalid = train("00201", "PUNE", "G", "08:00", "12:00")
    invalid["completeOrderedRoute"].insert(1, {"stationCode": "NGP", "arrivalTime": "10:00", "departureTime": None, "journeyDay": 1})
    for item in (recovered, invalid):
        for position, stop in enumerate(item["completeOrderedRoute"], 1):
            stop["sequence"] = position
    train_file.write_text(json.dumps([*trains, recovered, invalid]))
    report = import_timetable(source, timetable)
    assert report["counts"]["recovered_trains"] == 1
    assert report["counts"]["omitted_nonpassenger_points"] == 3
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        assert client.get("/health").json()["dataset"]["counts"]["recovered_trains"] == 1
        assert client.get("/stations", params={"q": "G"}).json()[0]["code"] == "G"
        outcome = search(client, "PUNE", "G", max_changes=0)
        row, = outcome["journeys"]
        assert row["legs"][0]["train_code"] == "00200"
        assert row["legs"][0]["intermediate_stations"] == [{"code": "NGP", "name": "NGP"}]
        unavailable, = client.get("/trains", params={"q": "00201"}).json()["trains"]
        assert not unavailable["schedule_available"]
        schedule = client.get("/trains/00201/schedule").json()["train"]
        assert schedule["reason"] == "missing or unexpected arrival/departure" and not schedule["stops"]


def test_station_directory_expands_lookup_and_recovers_declared_terminal(snapshot, tmp_path):
    source, timetable, primary, _ = snapshot
    supplement = tmp_path / "stations.geojson"

    def feature(code, name, city=None, coordinates=(75, 17), confidence="high", state="Maharashtra"):
        return {"type": "Feature", "geometry": {"type": "Point", "coordinates": coordinates},
                "properties": {"stn_code": code, "sttncode": code, "sttnname": name, "city": city,
                               "state": state, "railway": "CR", "code_source": "GatiShakti",
                               "match_method": "code", "match_confidence": confidence}}

    supplement.write_text(json.dumps({"type": "FeatureCollection", "features": [
        feature("NEW", "New Village Halt", "New Village"),
        feature("PUNE", "Pune Junction", "Pune"),
        feature("NDLS", "Conflicting Station", coordinates=(90, 25)),
        feature("LOW", "Unconfirmed station", confidence="low"),
        feature("NHLN", "Naharlagun", confidence="low", state="Arunachal Pradesh"),
        feature("JU", "Jodhpur Jn", state="Rajasthan"),
        feature("JDH", "Jam Jodhpur Jn", state="Gujarat"),
    ]}))
    train_file = source / "trains.json"
    trains = json.loads(train_file.read_text())
    recovered = train("00202", "PUNE", "NEW", "08:00", "10:00")
    recovered["completeOrderedRoute"][-1]["departureTime"] = "10:05"
    train_file.write_text(json.dumps([*trains, recovered]))
    report = import_timetable(source, timetable, station_directory=supplement)
    assert report["station_directory"]["counts"]["added_stations"] == 4
    assert report["station_directory"]["counts"]["corroborated_identities_without_coordinates"] == 1
    assert report["station_directory"]["counts"]["excluded_conflicting_matches"] == 1
    assert report["counts"]["recovered_terminal_events"] == 1
    assert import_timetable(source, timetable, station_directory=supplement) == report
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        matches = client.get("/stations", params={"q": "New Village"}).json()
        assert matches[0]["code"] == "NEW" and matches[0]["has_services"]
        assert matches[0]["state"] == "Maharashtra"
        assert client.get("/stations", params={"q": "Conflicting Station"}).json() == []
        assert client.get("/stations", params={"q": "LOW"}).json() == []
        naharlagun, = client.get("/stations", params={"q": "NHLN"}).json()
        assert naharlagun["state"] == "Arunachal Pradesh" and not naharlagun["has_services"]
        assert client.get("/stations", params={"q": "Jodhpur Junction"}).json()[0]["code"] == "JU"
        with connect(timetable, readonly=True) as db:
            assert tuple(db.execute("SELECT latitude,longitude FROM station_metadata WHERE code='NHLN'").fetchone()) == (None, None)
        result = search(client, "PUNE", "NEW", max_changes=0, nearby_alternatives=False)
        journey, = result["journeys"]
        assert journey["legs"][0]["train_code"] == "00202"
        assert journey["legs"][0]["arrival"].startswith("2030-02-11T10:00")
        assert journey["fare_paise"] is None
        assert client.get("/health").json()["dataset"]["station_directory"]["license"] == "CC-BY-4.0"


def test_verified_example_round_trips_through_imported_search(snapshot):
    _, timetable, primary, _ = snapshot
    with connect(timetable, readonly=True) as db:
        example = verified_example(db, first_date=date(2030, 2, 10))
    assert example["request"].journey_date == date(2030, 2, 11)
    assert example["train_code"] == "00123"
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        outcome = client.post("/journeys/search", json=example["request"].model_dump(mode="json")).json()
        assert [route["legs"][0]["train_code"] for route in outcome["journeys"]] == ["00123"]
        alias = search(client, "PUNE", "CSTM", max_changes=0)
        assert [route["legs"][0]["train_code"] for route in alias["journeys"]] == ["00123"]
        passing = search(client, "PUNE", "NDLS", max_changes=0)
        assert [route["legs"][0]["train_code"] for route in passing["journeys"]] == ["00128"]
        assert not search(client, "PUNE", "MMCT", max_changes=0)["journeys"]


def test_city_terminal_groups_and_transfer_enumeration(snapshot, monkeypatch):
    _, timetable, primary, _ = snapshot
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        exact = search(client, "PUNE", "MMCT", max_changes=0)
        assert not exact["journeys"]
        city = search(client, "PUNE", "MMCT", max_changes=0, destination_city=True)
        assert city["journeys"][0]["legs"][0]["destination"] == "CSMT"
        assert "no alighting schedules" in exact["empty_search"]["explanation"]
    with connect(timetable, readonly=True) as db:
        assert verify(db, "PUNE", "NGP", date(2030, 2, 11)) == (0, 1, 330)
    from algorithms import timetable_graph
    monkeypatch.setattr(timetable_graph, "MAX_STATION_ROWS", 2)
    with connect(timetable, readonly=True) as db:
        assert verify(db, "PUNE", "NGP", date(2030, 2, 11)) == (0, 1, 330)


def test_dijkstra_keeps_a_queued_journey_when_expansion_is_capped(monkeypatch):
    day = date(2030, 2, 11)

    def scheduled(train_code, source, destination, departure, arrival):
        return JourneyLeg(train_code, train_code, day, source, destination,
                          datetime(2030, 2, 11, departure, tzinfo=IST),
                          datetime(2030, 2, 11, arrival, tzinfo=IST), None, None)

    direct = scheduled("00100", "PUNE", "CSMT", 8, 11)
    feeder = scheduled("00101", "PUNE", "DD", 8, 9)
    onward = scheduled("00102", "DD", "CSMT", 10, 12)
    outgoing = {"PUNE": [feeder, direct], "DD": [onward]}
    graph = ScheduleGraph(outgoing, {station: [leg.departure for leg in legs] for station, legs in outgoing.items()})
    monkeypatch.setattr(dijkstra, "MAX_EXPANSIONS", 3)
    journey, capped = dijkstra.best_journey(
        graph, SearchRequest(source="PUNE", destination="CSMT", journey_date=day), criterion="elapsed",
    )
    assert capped and journey.legs == (direct,)


def test_imported_mode_uses_primary_accounts_and_blocks_timetable_edits(snapshot):
    _, timetable, primary, _ = snapshot
    password = "import-only test password"
    user = register(primary, "Research Admin", "research@example.test", password, role="admin")
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        session = client.post("/auth/login", json={"email": user.email, "password": password}).json()
        client.headers["Authorization"] = f"Bearer {session['access_token']}"
        assert client.put("/preferences", json={
            "travel_class": "Sleeper", "preference": "Best overall", "dark_mode": False,
        }).status_code == 200
        outcome = search(client, "PUNE", "CSMT")
        assert outcome["request"]["travel_class"] == "Any class"
        assert client.post("/saved", json={"history_id": outcome["history_id"],
                                          "journey_key": outcome["journeys"][0]["key"]}).status_code == 201
        assert client.get("/saved").json()[0]["snapshot"]["dataset_notice"].startswith("Imported")
        assert client.get("/history").json()[0]["dataset_mode"] == "imported"
        assert client.get("/admin/imports").json()["source"].startswith("https://github.com/")
        assert client.post("/admin/records/stations", json={"code": "NEW", "name": "New", "city": ""}).status_code == 409
        assert client.get("/admin/analytics").json()["fare_distribution"] == []
    with TestClient(create_app(primary)) as client:
        client.headers["Authorization"] = f"Bearer {session['access_token']}"
        assert client.get("/admin/analytics").json()["sources"] == []
        assert client.get("/saved").json()[0]["snapshot"]["fare_paise"] is None
