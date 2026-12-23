"""Progressive nearby searches, geographic distances and live-provider safeguards."""

import asyncio
from datetime import datetime, timezone, timedelta
from itertools import product
import json

import httpx2
from fastapi.testclient import TestClient
from nicegui import ui
from nicegui.testing import user_simulation

from backend.api import create_app
from backend.journey_service import group_passenger_results
from backend.models import SearchRequest
from backend.nearby import haversine_km
from backend.railway_provider import RailwayQuote, attach_availability
from database.railway_import import WEEKDAYS, import_timetable
from database.seed import seed
from frontend.layout import render_application
from frontend.services import ApiClient


def station(code, latitude, longitude):
    return {"code": code, "name": f"Fixture {code} Junction", "coordinates": {"latitude": latitude, "longitude": longitude}}


def train(code, source, destination, depart, arrive):
    return {"trainNumber": code, "trainName": f"Fixture {code}", "source": {"code": source},
            "destination": {"code": destination}, "runningDays": {day: day == "MON" for day in WEEKDAYS},
            "completeOrderedRoute": [
                {"sequence": 1, "stationCode": source, "journeyDay": 1, "arrivalTime": None, "departureTime": depart},
                {"sequence": 2, "stationCode": destination, "journeyDay": 1, "arrivalTime": arrive, "departureTime": None},
            ]}


def test_progressive_nearby_and_city_fallback(tmp_path):
    directory = tmp_path / "source"
    directory.mkdir()
    (directory / "stations.json").write_text(json.dumps([
        station("FROM", 18, 73), station("NEAR", 18.03, 73), station("DEST", 19, 74),
        station("NEAD", 19.03, 74), station("HUB", 18.5, 73.5), station("MISS", None, None),
        station("ZERO", 0, 0), station("FAR", 22, 78),
    ]))
    (directory / "trains.json").write_text(json.dumps([
        train("10001", "NEAR", "DEST", "08:00", "11:00"),
        train("10002", "NEAR", "HUB", "07:00", "08:00"),
        train("10003", "HUB", "NEAD", "08:30", "10:00"),
        train("10004", "MISS", "DEST", "09:00", "12:00"),
    ]))
    timetable, primary = tmp_path / "timetable.db", tmp_path / "primary.db"
    import_timetable(directory, timetable)
    seed(primary)
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        body = {"source": "FROM", "destination": "DEST", "journey_date": "2030-02-11",
                "source_city": True, "max_changes": 1, "nearby_radius_km": 10}
        result = client.post("/journeys/search", json=body).json()
        assert result["distinct_direct_count"] == result["distinct_connecting_count"] == 0
        assert result["distinct_nearby_count"] == 2
        assert any("No mapped city" in note for note in result["coverage_notes"])
        assert all(row["nearby"]["requested_source"] == "FROM" for row in result["journeys"])
        assert all(3 < row["nearby"]["source_distance_km"] < 4 for row in result["journeys"])
        connection = next(row for row in result["journeys"] if row["changes"])
        assert connection["legs"][0]["destination"] == connection["legs"][1]["source"] == "HUB"
        assert connection["waiting_minutes"] == 30
        exact = client.post("/journeys/search", json={**body, "source_city": False, "nearby_alternatives": False}).json()
        assert not exact["journeys"]
        missing = client.post("/journeys/search", json={**body, "source": "MISS"}).json()
        assert missing["distinct_direct_count"] == 1
        assert any("No usable coordinates" in note for note in missing["coverage_notes"])
        impossible = client.post("/journeys/search", json={**body, "source": "ZERO", "destination": "FAR"}).json()
        assert not impossible["journeys"]
        assert client.get("/railway/live").json()["available"] is False
        assert 3 < haversine_km((18, 73), (18.03, 73)) < 4

    async def exercise_ui():
        def root():
            render_application(ApiClient(transport=httpx2.ASGITransport(app=create_app(primary, timetable_path=timetable))))
        async with user_simulation(root) as user:
            await user.open("/")
            await user.should_see("Advanced Options", retries=15)
            next(iter(user.find(kind=ui.expansion, content="Advanced Options").elements)).set_value(True)
            await user.should_see("Include nearby station alternatives", retries=15)
            # The two autocomplete fields fetch their initial options independently.
            # Wait for both responses before selecting either station.
            for _ in range(100):
                source, = user.find(kind=ui.select, content="Source station").elements
                destination, = user.find(kind=ui.select, content="Destination station").elements
                if "FROM" in source.options and "DEST" in destination.options:
                    break
                await asyncio.sleep(0.05)
            assert "FROM" in source.options and "DEST" in destination.options
            with user.client:
                source.set_value("FROM")
                destination.set_value("DEST")
            city, = user.find(kind=ui.checkbox, content="All stations in source city").elements
            assert city.enabled
            if not city.value:
                user.find(kind=ui.checkbox, content="All stations in source city").click()
            target_city, = user.find(kind=ui.checkbox, content="All stations in destination city").elements
            if target_city.value:
                user.find(kind=ui.checkbox, content="All stations in destination city").click()
            assert city.value
            await user.should_see("City mapping has not been confirmed for the source station.", retries=15)
            user.find("Journey date").type("2030-02-11")
            user.find("Find My Journey").click()
            await user.should_see("Nearby station alternatives", retries=30)
            await user.should_see("Live seat availability unavailable — verify with Indian Railways.", retries=100)
            await user.should_not_see("Timetable snapshot source")
            user.find(kind=ui.button, content="Compare Routes").click()
            await user.should_see("Imported timetable snapshot", retries=12)
            await user.should_not_see("Synthetic timetable calculations")
    asyncio.run(exercise_ui())


def test_independent_city_and_nearby_checkbox_combinations(tmp_path):
    directory = tmp_path / "source"
    directory.mkdir()
    # City terminals are deliberately outside the 10 km geographic radius.
    # All endpoint combinations have a distinct train so each checkbox's effect is observable.
    (directory / "stations.json").write_text(json.dumps([
        {**station("FROM", 18, 73), "city": "Source City"},
        {**station("FSUB", 18.5, 73), "city": "Source City"},
        station("FNEAR", 18.02, 73),
        {**station("FNOCO", None, None), "city": "Source City"},
        {**station("DEST", 19, 74), "city": "Target City"},
        {**station("DSUB", 19.5, 74), "city": "Target City"},
        station("DNEAR", 19.02, 74),
    ]))
    (directory / "trains.json").write_text(json.dumps([
        train(str(11000 + index), origin, destination, "08:00", "11:00")
        for index, (origin, destination) in enumerate(product(("FROM", "FSUB", "FNEAR", "FNOCO"), ("DEST", "DSUB", "DNEAR")))
    ]))
    timetable, primary = tmp_path / "timetable.db", tmp_path / "primary.db"
    import_timetable(directory, timetable)
    seed(primary)

    labels = ("All stations in source city", "All stations in destination city", "Include nearby station alternatives")
    flags = ("source_city", "destination_city", "nearby_alternatives")
    combinations = list(product((False, True), repeat=3))

    async def exercise():
        api = ApiClient(transport=httpx2.ASGITransport(app=create_app(primary, timetable_path=timetable)))
        await api.health()
        # Capture the actual request and response through the real frontend HTTP adapter.
        outcomes = []
        search = api.search

        async def checked_search(options):
            result = await search(options)
            outcomes.append(result)
            return result

        api.search = checked_search

        def root():
            render_application(api)

        async with user_simulation(root) as user:
            await user.open("/")
            user.find(kind=ui.button, content="Plan Journey").click()
            await user.should_see(marker="planner-advanced")
            next(iter(user.find(marker="planner-advanced").elements)).set_value(True)
            await user.should_see(labels[0])
            for _ in range(50):
                source, = user.find(kind=ui.select, content="Source station").elements
                destination, = user.find(kind=ui.select, content="Destination station").elements
                if "FROM" in source.options and "DEST" in destination.options:
                    break
                await asyncio.sleep(0.05)
            with user.client:
                source.set_value("FROM")
                destination.set_value("DEST")
                changes, = user.find(kind=ui.select, content="Maximum train changes").elements
                changes.set_value(0)
                radius, = user.find(kind=ui.select, content="Maximum nearby radius").elements
                radius.set_value(10)
                user.find("Journey date").type("2030-02-11")

            def checkboxes():
                return [next(iter(user.find(kind=ui.checkbox, content=label).elements)) for label in labels]

            for index, combination in enumerate(combinations, start=1):
                for label, checkbox, selected in zip(labels, checkboxes(), combination):
                    assert checkbox.enabled
                    if checkbox.value != selected:
                        user.find(kind=ui.checkbox, content=label).click()
                assert tuple(checkbox.value for checkbox in checkboxes()) == combination
                # Refresh through ordinary navigation without resetting the choices.
                user.find(kind=ui.button, content="Dashboard").click()
                await user.should_see("Intelligence Behind Every Journey.", retries=30)
                user.find(kind=ui.button, content="Plan Journey").click()
                await user.should_see(marker="planner-advanced", retries=30)
                next(iter(user.find(marker="planner-advanced").elements)).set_value(True)
                await asyncio.sleep(0.15)
                assert tuple(checkbox.value for checkbox in checkboxes()) == combination
                user.find(kind=ui.button, content="Find My Journey").click()
                await user.should_see("Modify search", retries=50)
                assert len(outcomes) == index
                result = outcomes[-1]
                assert tuple(result["request"][flag] for flag in flags) == combination
                origins = {"FROM"} | ({"FSUB", "FNOCO"} if combination[0] else set()) | ({"FNEAR"} if combination[2] else set())
                destinations = {"DEST"} | ({"DSUB"} if combination[1] else set()) | ({"DNEAR"} if combination[2] else set())
                actual = {(row["legs"][0]["source"], row["legs"][-1]["destination"]) for row in result["journeys"]}
                assert actual == set(product(origins, destinations)), combination
                user.find(kind=ui.button, content="Modify search").click()
                await user.should_see(marker="planner-advanced", retries=30)
                next(iter(user.find(marker="planner-advanced").elements)).set_value(True)
                await asyncio.sleep(0.15)
                assert tuple(checkbox.value for checkbox in checkboxes()) == combination

            result = await api.request("POST", "/journeys/search", body={
                "source": "FNOCO", "destination": "DEST", "journey_date": "2030-02-11", "max_changes": 0,
                "source_city": False, "destination_city": False, "nearby_alternatives": True, "nearby_radius_km": 10,
            })
            assert any("No usable coordinates for FNOCO" in note for note in result["coverage_notes"])
            origins = {row["legs"][0]["source"] for row in result["journeys"]}
            assert origins == {"FNOCO", "FROM", "FSUB"}
            assert all(row["nearby"]["source_distance_km"] is None for row in result["journeys"]
                       if row["legs"][0]["source"] != "FNOCO")

    asyncio.run(exercise())


def test_grouping_keeps_distinct_service_instances_and_endpoints():
    base = {"changes": 0, "legs": [{"train_code": "01001", "service_date": "2030-02-11", "source": "AA", "destination": "BB"}]}
    another_date = {**base, "key": "b", "legs": [{**base["legs"][0], "service_date": "2030-02-12"}]}
    another_station = {**base, "key": "c", "legs": [{**base["legs"][0], "source": "CC"}], "nearby": {"requested_source": "AA"}}
    grouped = group_passenger_results({"journeys": [{**base, "key": "a"}, another_date, another_station]})
    assert grouped["distinct_direct_count"] == 2 and grouped["distinct_nearby_count"] == 1


def test_imported_three_transfers_with_passenger_limit(tmp_path):
    directory = tmp_path / "source"
    directory.mkdir()
    codes = ("AA", "BB", "CC", "DD", "EE")
    (directory / "stations.json").write_text(json.dumps([station(code, 18 + i, 73) for i, code in enumerate(codes)]))
    (directory / "trains.json").write_text(json.dumps([
        train(f"1000{i+1}", source, target, f"{8+2*i:02}:00", f"{9+2*i:02}:00")
        for i, (source, target) in enumerate(zip(codes, codes[1:]))
    ]))
    timetable, primary = tmp_path / "timetable.db", tmp_path / "primary.db"
    import_timetable(directory, timetable)
    seed(primary)
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        query = {"source": "AA", "destination": "EE", "journey_date": "2030-02-11", "nearby_alternatives": False}
        assert not client.post("/journeys/search", json={**query, "max_changes": 2}).json()["journeys"]
        result = client.post("/journeys/search", json={**query, "max_changes": 3}).json()
        row, = result["journeys"]
        assert row["changes"] == 3 and row["waiting_minutes"] == 180
        assert [leg["train_code"] for leg in row["legs"]] == ["10001", "10002", "10003", "10004"]


def test_provider_verifies_all_legs_and_handles_errors():
    request = SearchRequest(source="AA", destination="CC", journey_date="2030-02-11", check_availability=True)
    legs = [dict(train_code="10001", service_date="2030-02-11", departure="2030-02-11T08:00:00+05:30", source="AA", destination="BB"),
            dict(train_code="10002", service_date="2030-02-11", departure="2030-02-11T11:00:00+05:30", source="BB", destination="CC")]

    class FixtureProvider:
        def __init__(self, failure=False, stale=False):
            self.failure, self.stale = failure, stale

        async def quote(self, query):
            if self.failure and query.train == "10002":
                raise RuntimeError("provider rate limit")
            return RailwayQuote(query, "available", datetime.now(timezone.utc) - (timedelta(minutes=10) if self.stale else timedelta()),
                                seats=3, fare_paise=10000)

    async def exercise():
        for failure, stale, expected in ((False, False, "available"), (True, False, "unknown"), (False, True, "unknown")):
            result = {"journeys": [{"legs": [dict(leg) for leg in legs]}]}
            await attach_availability(result, request, FixtureProvider(failure, stale))
            row = result["journeys"][0]
            assert row["availability_status"] == expected
            assert row["live_fare_paise"] == (20000 if expected == "available" else None)
    asyncio.run(exercise())
