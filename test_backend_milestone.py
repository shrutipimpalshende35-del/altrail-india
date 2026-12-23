from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from algorithms import bfs, dijkstra
from algorithms.graph import build_graph
from algorithms.recommendation import rank_journeys
from backend import admin, auth, catalog
from backend.api import create_app
from backend.fare_service import fare_options
from backend.journey_service import search
from backend.models import RoutePreference, SearchRequest, User
from database.db import connect, initialize
from database.importer import import_bundle, read_directory
from database.repositories import read_fares, read_trains
from database.seed import DEMO_DIRECTORY, seed

MONDAY = "2030-02-11"
DEMO_PASSWORD = "Example-only-password-431"


@pytest.fixture
def db(tmp_path: Path):
    path = tmp_path / "test.db"
    assert seed(path).accepted == 70
    return path


def request_for(**changes):
    return SearchRequest(**{
        "source": "NDLS", "destination": "CSMT", "journey_date": MONDAY, **changes,
    })


def codes(journey):
    return tuple(leg["train_code"] for leg in journey["legs"])


def test_schema_seed_preserves_users_and_enforces_foreign_keys(db):
    with connect(db, write=True) as connection:
        connection.execute("INSERT INTO users(name,email,password_hash) VALUES (?, ?, ?)", ("Fixture", "f@example.test", "fixture"))
    initialize(db)
    assert seed(db).accepted == 0
    with connect(db) as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM users").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM trains").fetchone()[0] == 10
    with pytest.raises(sqlite3.IntegrityError):
        with connect(db, write=True) as connection:
            connection.execute("INSERT INTO service_days VALUES (?, ?)", ("UNKNOWN", 0))


def test_database_catalog_and_exact_fares(db):
    assert catalog.stations(db, "mumbai")[0].code == "CSMT"
    assert catalog.stations(db, "' OR 1=1 --") == []
    assert catalog.trains(db, "sYn01")[0]["code"] == "SYN01"
    assert catalog.timetable(db, "syn07").stops[1].arrival_day == 1
    assert catalog.estimated_fares(db, "syn01", "ndls", "csmt")[0]["amount_paise"] == 162_000
    assert not catalog.estimated_fares(db, "syn01", "csmt", "ndls")


@pytest.mark.parametrize("field,value,expected", [
    ("max_changes", 0, [("SYN01",)]),
    ("budget_paise", 83_000, [("SYN02", "SYN05", "SYN06")]),
    ("budget_paise", 70_000, []),
    ("min_transfer_minutes", 36, [("SYN01",), ("SYN02", "SYN01")]),
    ("max_duration_minutes", 719, []),
    ("travel_class", "AC 3 Tier", [("SYN01",)]),
    ("travel_class", "AC 2 Tier", []),
    ("journey_date", "2030-02-12", []),
    ("destination", "MAO", []),
])
def test_timetable_search_filters(db, field, value, expected):
    outcome = search(db, request_for(**{field: value}))
    assert not outcome["truncated"]
    assert sorted(map(codes, outcome["journeys"])) == sorted(expected)


def test_direct_and_transfer_metrics(db):
    direct = search(db, request_for(max_changes=0))["journeys"][0]
    assert (direct["duration_minutes"], direct["waiting_minutes"], direct["fare_paise"], direct["changes"]) == (
        720, 0, 162_000, 0,
    )
    one = search(db, request_for(max_changes=1, budget_paise=90_000))["journeys"][0]
    assert codes(one) == ("SYN02", "SYN03")
    assert (one["onboard_minutes"], one["waiting_minutes"], one["duration_minutes"], one["fare_paise"]) == (
        775, 35, 810, 85_000,
    )
    two = search(db, request_for(budget_paise=83_000))["journeys"][0]
    assert (two["onboard_minutes"], two["waiting_minutes"], two["duration_minutes"], two["changes"]) == (
        710, 60, 770, 2,
    )


def test_after_midnight_boarding_preserves_service_date(db):
    result = search(db, request_for(source=" ngp ", destination="hwh", journey_date="2030-02-12"))
    night = next(row for row in result["journeys"] if codes(row) == ("SYN07",))
    assert night["legs"][0]["service_date"] == MONDAY
    assert night["legs"][0]["departure"] == "2030-02-12T06:40:00+05:30"
    assert night["duration_minutes"] == 980
    assert not search(db, request_for(source="PUNE", destination="NGP", journey_date="2030-02-12"))["journeys"]


def test_algorithms_match_independent_expected_order(db):
    request = request_for()
    with connect(db) as connection:
        graph = build_graph(read_trains(connection), fare_options(read_fares(connection, "Any class")), request)
    routes, limited = bfs.find_journeys(graph, request)
    assert [route.changes for route in routes] == sorted(route.changes for route in routes)
    assert not limited
    assert len({route.key for route in routes}) == len(routes) == 4
    fastest, _ = dijkstra.best_journey(graph, request, criterion="elapsed")
    cheapest, _ = dijkstra.best_journey(graph, request, criterion="fare_paise")
    assert (fastest.elapsed, cheapest.fare_paise, fastest.legs[0].train_code) == (720, 82_000, "SYN01")
    assert [row["journey"].key for row in rank_journeys(routes, RoutePreference.OVERALL)] == [
        row["journey"].key for row in rank_journeys([*reversed(routes), routes[0]], RoutePreference.OVERALL)
    ]
    assert rank_journeys([fastest], RoutePreference.OVERALL)[0]["score"] == 100
    for preference, expected in (
        (RoutePreference.FASTEST, ("SYN01",)),
        (RoutePreference.CHEAPEST, ("SYN02", "SYN05", "SYN06")),
        (RoutePreference.CHANGES, ("SYN01",)),
        (RoutePreference.WAITING, ("SYN01",)),
    ):
        assert codes(search(db, request_for(preference=preference))["journeys"][0]) == expected


@pytest.mark.parametrize("table,old,new,expected", [
    ("stations", "Delhi,Delhi", "Delhi,Delhi,extra", "number of cells"),
    ("stations", "NDLS,New Delhi,Delhi", "NDLS,,Delhi", "characters"),
    ("train_stops", "12:00,0,,", "05:00,0,,", "out-of-order"),
    ("fares", "Sleeper,162000", "Sleeper,-1", "whole number"),
    ("service_days", "SYN01,2", "SYN01,0", "duplicate key"),
    ("train_stops", "SYN02,2,BRC", "SYN02,2,ZZZ", "unknown station"),
])
def test_invalid_csv_leaves_railway_tables_unchanged(tmp_path, table, old, new, expected):
    path = tmp_path / "import.db"
    initialize(path)
    files = read_directory(DEMO_DIRECTORY)
    files[table] = files[table].replace(old, new, 1)
    report = import_bundle(files, path=path, source="test")
    assert report.accepted == 0 and report.rejected == 70
    assert any(expected in message for message in report.errors)
    with connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM stations").fetchone()[0] == 0
        assert connection.execute("SELECT rejected FROM import_logs").fetchone()[0] == 70


def test_password_hashes_are_salted_and_tokens_expire(db, monkeypatch):
    monkeypatch.setattr(auth.time, "time", lambda: 100_000)
    first = auth.register(db, "First", "first@example.test", DEMO_PASSWORD)
    auth.register(db, "Second", "second@example.test", DEMO_PASSWORD)
    assert auth.login(db, first.email, DEMO_PASSWORD)[0] == first
    _, token, expires = auth.login(db, first.email, DEMO_PASSWORD)
    with connect(db) as connection:
        hashes = [row[0] for row in connection.execute("SELECT password_hash FROM users ORDER BY id")]
        tokens = [row[0] for row in connection.execute("SELECT token_hash FROM sessions")]
    assert len(set(hashes)) == 2
    assert all(DEMO_PASSWORD not in item and item.startswith("scrypt-v1$") for item in hashes)
    assert token not in tokens and auth.session_user(db, token) == first
    monkeypatch.setattr(auth.time, "time", lambda: expires)
    with pytest.raises(auth.AuthenticationError):
        auth.session_user(db, token)


def register_and_login(client, address):
    payload = {"email": address, "password": DEMO_PASSWORD}
    registration = client.post("/auth/register", json={**payload, "name": "Fixture"})
    assert registration.status_code == 201 and "password_hash" not in registration.json()
    login = client.post("/auth/login", json=payload)
    assert login.status_code == 200
    return {"Authorization": "Bearer " + login.json()["access_token"]}


def test_api_validation_and_owned_user_data(db):
    with TestClient(create_app(db)) as client:
        first = register_and_login(client, "first@example.test")
        second = register_and_login(client, "second@example.test")
        request = request_for().model_dump(mode="json")
        assert client.get("/health").status_code == 200
        assert client.post("/auth/login", json={"email": "first@example.test", "password": "wrong"}).status_code == 401
        assert client.post("/auth/register", json={"name": "Again", "email": "FIRST@example.test",
                                                    "password": DEMO_PASSWORD}).status_code == 409
        leaked = client.post("/auth/register", json={"password": "do-not-echo"}).text
        assert "do-not-echo" not in leaked
        assert client.post("/auth/register", json={"name": "Injected role", "email": "role@example.test",
                                                   "password": DEMO_PASSWORD, "role": "admin"}).status_code == 422
        assert client.post("/journeys/search", json={**request, "source": "ZZZ"}).status_code == 422
        assert client.post("/journeys/search", json={**request, "max_changes": -1}).status_code == 422
        guest = client.post("/journeys/search", json=request).json()
        assert guest["history_id"] is None and guest["journeys"]
        result = client.post("/journeys/search", headers=first, json=request).json()
        key = result["journeys"][0]["key"]
        compare = client.post("/journeys/compare", json={"request": result["request"], "keys": [key]})
        assert compare.status_code == 200 and compare.json()["journeys"][0]["key"] == key
        save = {"history_id": result["history_id"], "journey_key": key}
        assert client.post("/saved", headers=second, json=save).status_code == 404
        saved_id = client.post("/saved", headers=first, json=save).json()["id"]
        assert client.delete(f"/saved/{saved_id}", headers=second).status_code == 404
        assert client.get("/history", headers=second).json() == []
        assert client.put("/preferences", headers=first, json={"dark_mode": True}).json()["dark_mode"]
        assert not client.get("/preferences", headers=second).json()["dark_mode"]
        assert client.delete("/history", headers=first).json()["removed"] == 1
        assert client.get("/saved", headers=first).json()[0]["snapshot"]["key"] == key
        assert client.delete(f"/saved/{saved_id}", headers=first).status_code == 204
        assert client.post("/auth/logout", headers=first).status_code == 204
        assert client.get("/auth/me", headers=first).status_code == 401


def test_admin_authorization_manages_schedules_and_is_transactional(db):
    with pytest.raises(PermissionError):
        admin.logs(db, User(1, "Fixture", "fixture@example.test", "user"))
    owner = auth.register(db, "Admin", "admin@example.test", DEMO_PASSWORD, role="admin")
    with TestClient(create_app(db)) as client:
        normal = register_and_login(client, "normal@example.test")
        _, token, _ = auth.login(db, owner.email, DEMO_PASSWORD)
        elevated = {"Authorization": "Bearer " + token}
        assert client.get("/admin/imports").status_code == 401
        assert client.get("/admin/imports", headers=normal).status_code == 403
        assert client.get("/admin/analytics", headers=elevated).json()["sources"] == []
        station = {"code": "PUNE", "name": "Pune Junction", "city": "Pune"}
        assert client.request("DELETE", "/admin/records/stations", headers=elevated, json=station).status_code == 409
        draft = {"code": "SYN11", "name": "Synthetic Draft"}
        assert client.post("/admin/records/trains", headers=normal, json=draft).status_code == 403
        assert client.post("/admin/records/trains", headers=elevated, json=draft).status_code == 201
        stops = [
            dict(position=1, station_code="NDLS", arrival=None, arrival_day=None, departure="10:00", departure_day=0),
            dict(position=2, station_code="BRC", arrival="13:00", arrival_day=0, departure=None, departure_day=None),
        ]
        body = {"stops": stops, "weekdays": [0]}
        assert client.put("/admin/schedules/SYN11", headers=elevated, json=body).status_code == 200
        fare = {"train_code": "SYN11", "source": "NDLS", "destination": "BRC",
                "travel_class": "Sleeper", "amount_paise": 30_000}
        assert client.post("/admin/records/fares", headers=elevated, json=fare).status_code == 201
        assert client.put("/admin/schedules/SYN11", headers=elevated, json=body).status_code == 200
        stops[1]["arrival"] = "09:00"
        assert client.put("/admin/schedules/SYN11", headers=elevated, json=body).status_code == 422
        assert client.get("/trains/SYN11/schedule").json()["train"]["stops"][1]["arrival"] == "13:00:00"
        assert client.post("/journeys/search", headers=normal, json=request_for().model_dump(mode="json")).status_code == 200
        assert client.get("/admin/analytics", headers=elevated).json()["sources"] == [{"value": "NDLS", "count": 1}]
