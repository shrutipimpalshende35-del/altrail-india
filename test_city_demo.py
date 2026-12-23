"""Regression tests for the reported search and the opt-in city timetable."""

import asyncio

import httpx2
import pytest
from fastapi.testclient import TestClient
from nicegui import ui
from nicegui.testing import user_simulation

from backend.api import create_app
from database.db import DATABASE, connect
from database.seed import seed
from frontend.layout import render_application
from frontend.services import ApiClient
from research.expanded_dataset import EXPANDED_DATABASE, seed_city_demo


@pytest.fixture
def primary(tmp_path):
    path = tmp_path / "primary.db"
    assert not seed(path).errors
    return path


@pytest.fixture
def city(tmp_path):
    path = tmp_path / "city.db"
    assert not seed_city_demo(path).errors
    return path


def find(client, source, destination, day, **filters):
    response = client.post("/journeys/search", json={
        "source": source, "destination": destination, "journey_date": day, **filters,
    })
    assert response.status_code == 200
    return response.json()


def test_primary_pune_to_mumbai_has_no_directed_path(primary):
    with TestClient(create_app(primary)) as client:
        for filters in ({}, {"max_changes": 4, "min_transfer_minutes": 0}):
            result = find(client, "pune", "csmt", "2026-12-17", **filters)
            assert result["journeys"] == [] and not result["truncated"]
            assert "no scheduled path from PUNE to CSMT" in result["empty_search"]["explanation"]
            assert result["empty_search"]["alternative_dates"] == []
        reverse = find(client, "CSMT", "PUNE", "2026-12-21")
        assert reverse["journeys"][0]["legs"][0]["train_code"] == "SYN10"


def test_original_routes_and_date_recovery(primary):
    with TestClient(create_app(primary)) as client:
        delhi = find(client, "NDLS", "CSMT", "2026-12-21")
        assert len(delhi["journeys"]) == 4
        assert delhi["journeys"][0]["legs"][0]["train_code"] == "SYN01"
        pune = find(client, "PUNE", "NGP", "2026-12-18")["journeys"][0]
        assert pune["legs"][0]["train_code"] == "SYN07"
        assert pune["legs"][0]["arrival"].startswith("2026-12-19T06:30")
        empty = find(client, "NDLS", "CSMT", "2026-12-17", travel_class="AC 3 Tier", budget_paise=255_000)
        alternatives = empty["empty_search"]["alternative_dates"]
        assert alternatives == ["2026-12-21", "2026-12-23"]
        for day in alternatives:
            assert find(client, "NDLS", "CSMT", day, travel_class="AC 3 Tier", budget_paise=255_000)["journeys"]
        tight = find(client, "NDLS", "CSMT", "2026-12-17", travel_class="AC 3 Tier", budget_paise=254_999)
        assert tight["empty_search"]["alternative_dates"] == []


def test_city_demo_is_idempotent_and_separate(city):
    for path in (DATABASE, EXPANDED_DATABASE):
        with pytest.raises(ValueError, match="separate database"):
            seed_city_demo(path)
    assert seed_city_demo(city).accepted == 0
    with connect(city) as connection:
        tables = ("stations", "trains", "train_stops", "service_days", "fares")
        assert [connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables] == [51, 108, 273, 121, 431]
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not connection.execute("PRAGMA foreign_key_check").fetchall()


@pytest.mark.parametrize(("source", "destination", "day", "codes", "fare", "elapsed"), [
    ("PUNE", "CSMT", "2026-12-17", ["SYNC01"], 38_000, 210),
    ("NDLS", "CSMT", "2026-12-17", ["SYNC03"], 159_000, 810),
    ("PUNE", "NGP", "2026-12-17", ["SYNC04"], 55_000, 480),
    ("PUNE", "HYB", "2026-12-17", ["SYNC01", "SYNC06"], 110_000, 915),
    ("NGP", "MAS", "2026-12-18", ["SYNC05", "SYNC07", "SYNC08"], 147_000, 1215),
])
def test_city_journeys(city, source, destination, day, codes, fare, elapsed):
    with TestClient(create_app(city)) as client:
        result = find(client, source, destination, day)
        row = next(row for row in result["journeys"] if [leg["train_code"] for leg in row["legs"]] == codes)
        assert (row["fare_paise"], row["duration_minutes"], row["changes"]) == (fare, elapsed, len(codes) - 1)
        assert "synthetic" in result["notice"] and "estimates" in result["notice"]


def test_alternative_date_reopens_planner_and_searches(primary):
    async def exercise():
        def root():
            render_application(ApiClient(transport=httpx2.ASGITransport(app=create_app(primary))))

        async with user_simulation(root) as user:
            await user.open("/")
            await user.should_see("Find My Journey")
            await user.should_not_see("Backend connected · Synthetic timetable")
            source, = user.find(kind=ui.select, content="Source station").elements
            destination, = user.find(kind=ui.select, content="Destination station").elements
            for _ in range(12):
                if "NDLS" in source.options:
                    break
                await asyncio.sleep(0.05)
            with user.client:
                source.set_value("NDLS")
                destination.set_value("CSMT")
            user.find("Journey date").type("2030-02-14")
            user.find("Find My Journey").click()
            await user.should_see("Alternative synthetic travel dates", retries=15)
            user.find("Mon, 18 Feb 2030").click()
            await user.should_see("Find My Journey", retries=15)
            user.find("Find My Journey").click()
            await user.should_see("SYN01", retries=15)

    asyncio.run(exercise())
