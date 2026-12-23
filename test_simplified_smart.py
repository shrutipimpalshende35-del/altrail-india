"""Smart Finder, concise navigation and evidence-based passenger recommendations."""

import asyncio
from datetime import datetime
import json

import httpx2
from fastapi.testclient import TestClient
from nicegui import ui
from nicegui.testing import user_simulation

from backend.api import create_app
from backend.models import IST
from database.railway_import import WEEKDAYS, import_timetable
from database.seed import seed
from frontend.calculated import recommendation_labels, why_this_journey
from frontend.layout import render_application
from frontend.navigation import DESTINATIONS
from frontend.services import ApiClient


def test_smart_finder_direct_connection_and_nearby_modes(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    station_data = [("FROM", 18, 73, "Source City"), ("MISS", 18.04, 73, "Source City"),
                    ("HUB", 18.5, 73.5, ""), ("DEST", 19, 74, "Target City")]
    (source / "stations.json").write_text(json.dumps([
        {"code": code, "name": code, "city": city, "coordinates": {"latitude": lat, "longitude": lon}}
        for code, lat, lon, city in station_data
    ]))

    def train(code, origin, destination, departure, arrival):
        return {"trainNumber": code, "trainName": f"Fixture {code}", "source": {"code": origin},
                "destination": {"code": destination}, "runningDays": {day: True for day in WEEKDAYS},
                "completeOrderedRoute": [
                    {"sequence": 1, "stationCode": origin, "journeyDay": 1, "arrivalTime": None, "departureTime": departure},
                    {"sequence": 2, "stationCode": destination, "journeyDay": 1, "arrivalTime": arrival, "departureTime": None}]}

    (source / "trains.json").write_text(json.dumps([
        *(train(str(11000 + i), "FROM", "DEST", f"{8+i:02}:00", f"{11+i:02}:00") for i in range(5)),
        train("12001", "MISS", "HUB", "07:00", "08:00"), train("12002", "HUB", "DEST", "08:30", "11:00"),
    ]))
    timetable, primary = tmp_path / "timetable.db", tmp_path / "primary.db"
    import_timetable(source, timetable)
    seed(primary)
    with TestClient(create_app(primary, timetable_path=timetable)) as client:
        request = {"source": "MISS", "destination": "DEST", "journey_date": "2030-02-11",
                   "automatic_alternatives": False, "source_city": True, "destination_city": True,
                   "nearby_alternatives": True, "max_changes": 4}
        direct_only = client.post("/journeys/search", json=request).json()
        assert not direct_only["journeys"]
        assert direct_only["request"]["max_changes"] == 0
        assert not any(direct_only["request"][key] for key in ("source_city", "destination_city", "nearby_alternatives"))
        smart = client.post("/journeys/search", json={**request, "automatic_alternatives": True, "max_changes": 1}).json()
        assert smart["distinct_connecting_count"] >= 1
        assert smart["distinct_nearby_count"] >= 5
        assert any([leg["train_code"] for leg in row["legs"]] == ["12001", "12002"] for row in smart["journeys"])
        sufficient = client.post("/journeys/search", json={**request, "source": "FROM", "automatic_alternatives": True}).json()
        assert sufficient["distinct_direct_count"] == 5
        assert sufficient["distinct_nearby_count"] == 0
        assert client.get("/admin/records/stations").status_code == 401


def test_labels_and_explanation_use_real_characteristics():
    direct = {"key": "a", "score": 95, "duration_minutes": 180, "changes": 0, "waiting_minutes": 0,
              "fare_paise": 40000, "legs": [{"source": "AA", "destination": "BB"}]}
    connection = {"key": "b", "score": 85, "duration_minutes": 150, "changes": 1, "waiting_minutes": 30,
                  "fare_paise": None, "legs": [{"source": "AA", "destination": "HH"}, {"source": "HH", "destination": "BB"}]}
    nearby = {"key": "c", "score": 90, "duration_minutes": 200, "changes": 0, "waiting_minutes": 0,
              "fare_paise": None, "nearby": {"requested_source": "AA", "requested_destination": "BB",
              "source_distance_km": 3.2, "destination_distance_km": 0}, "legs": [{"source": "CC", "destination": "BB"}]}
    result = {"journeys": [direct, connection, nearby], "request": {"nearby_alternatives": True, "nearby_radius_km": 10}}
    labels = recommendation_labels(result)
    assert labels["a"] == ["Best Overall", "Minimum Transfers"]
    assert labels["b"] == ["Fastest Journey", "Best Alternative"]
    assert labels["c"] == ["Nearby Station Option"]
    assert "Lowest Fare" not in [label for group in labels.values() for label in group]
    assert "1 train change" in why_this_journey(connection) and "30m" in why_this_journey(connection)
    assert "3.2 km straight-line" in why_this_journey(nearby)
    direct["live_fare_paise"] = 40000
    direct["legs"][0]["live_quote"] = {"fare_paise": 40000, "observed_at": datetime.now(IST).isoformat()}
    assert "Lowest Fare" in recommendation_labels(result)["a"]
    assert "Verified enquiry fare" in why_this_journey(direct)


def test_passenger_sidebar_and_master_option(tmp_path):
    primary = tmp_path / "accounts.db"
    seed(primary)

    async def exercise():
        api = ApiClient(transport=httpx2.ASGITransport(app=create_app(primary)))
        await api.health()

        def root():
            render_application(api)

        async with user_simulation(root) as user:
            await user.open("/")
            assert [item.label for item in DESTINATIONS] == ["Dashboard", "Plan Journey", "Explore Trains", "Saved Journeys", "Help & About"]
            for label in ("Search History", "Analytics", "Settings", "Railway Administration", "Compare Routes"):
                await user.should_not_see(kind=ui.button, content=label)
            master, = user.find(kind=ui.checkbox, content="Automatically find alternative routes").elements
            advanced, = user.find(kind=ui.expansion, content="Advanced Options").elements
            assert master.value is True and advanced.value is False
            user.find(kind=ui.checkbox, content="Automatically find alternative routes").click()
            user.find(kind=ui.button, content="Plan Journey").click()
            await user.should_see(marker="planner-advanced")
            assert not next(iter(user.find(kind=ui.checkbox, content="Automatically find alternative routes").elements)).value
            user.find(marker="account-control").click()
            await user.should_see("Settings")
            await user.should_not_see(kind=ui.button, content="Railway Administration")

    asyncio.run(exercise())
