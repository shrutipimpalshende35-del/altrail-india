"""Regression checks for the V2.1 account and planner refinements."""

import asyncio

from fastapi.testclient import TestClient
from nicegui import ui
from nicegui.testing import user_simulation

from backend.api import create_app
from database.seed import seed
from frontend.accounts import validate_registration
from frontend.calculated import filtered_routes
from frontend.layout import render_application
from frontend.navigation import DASHBOARD, DETAILS, LOGIN, PLANNER, REGISTER, RESULTS, NavigationHistory


def test_password_policy_and_existing_login(tmp_path, monkeypatch):
    monkeypatch.delenv("ALTRAIL_ENV", raising=False)
    monkeypatch.delenv("ALTRAIL_PUBLIC_ORIGIN", raising=False)
    monkeypatch.delenv("ALTRAIL_PASSWORD_MIN_LENGTH", raising=False)
    database = tmp_path / "accounts.db"
    seed(database)
    with TestClient(create_app(database)) as client:
        def registration(password, confirmation, email="learner@example.test"):
            return client.post("/auth/register", json={"name": "Learner", "email": email,
                               "password": password, "confirm_password": confirmation})

        short = registration("abcde", "abcde")
        assert short.status_code == 422
        assert short.json()["detail"] == "Password must contain at least 6 characters."
        empty = registration("", "")
        assert empty.status_code == 422
        assert empty.json()["detail"] == "Password must contain at least 6 characters."
        long = registration("a" * 129, "abcdef")
        assert long.status_code == 422
        assert long.json()["detail"][0]["msg"] == "Password must contain no more than 128 characters."
        assert "a" * 129 not in long.text
        assert registration("abcdef", "abcdeg").status_code >= 400
        assert registration("abcdef", "abcdef").status_code < 300
        assert registration("Longer!12345", "Longer!12345", "other@example.test").status_code < 300
        monkeypatch.setenv("ALTRAIL_ENV", "production")
        production = registration("abcdef", "abcdef", "new@example.test")
        assert production.status_code == 422
        assert production.json()["detail"] == "Password must contain at least 12 characters."
        assert registration("Longer!12345", "Longer!12345", "new@example.test").status_code < 300
        assert client.post("/auth/login", json={"email": "learner@example.test", "password": "abcdef"}).status_code == 200
    assert validate_registration("Learner", "a@example.test", "abcdef", "abcdef", True) is None


def test_navigation_history_and_sort():
    history = NavigationHistory()
    history.visit(DASHBOARD, PLANNER)
    history.visit(PLANNER, RESULTS)
    history.visit(RESULTS, DETAILS)
    assert history.back() == RESULTS
    assert history.back() == PLANNER
    history.visit(PLANNER, LOGIN)
    history.visit(LOGIN, REGISTER)
    assert history.back() == LOGIN
    history.clear()
    assert history.back() == DASHBOARD
    routes = [{"changes": 0, "fare_paise": None}, {"changes": 1, "fare_paise": 50000}]
    assert filtered_routes(routes, "All journeys", "Known fare") == routes[::-1]
    assert filtered_routes(routes, "Alternative connecting journeys", "Recommended") == routes[1:]


def test_planner_budget_and_back_controls():
    async def exercise():
        async with user_simulation(render_application) as user:
            client = await user.open("/")
            user.find(kind=ui.button, content="Plan Journey").click()
            await user.should_see(marker="planner-advanced")
            next(iter(user.find(marker="planner-advanced").elements)).set_value(True)
            source, = user.find(kind=ui.select, content="Source station").elements
            destination, = user.find(kind=ui.select, content="Destination station").elements
            slider, = user.find(kind=ui.slider).elements
            budget, = user.find(kind=ui.number, content="Maximum budget (₹)").elements
            assert slider.value == 1500 and budget.value is None
            with client:
                source.set_value("NDLS")
                destination.set_value("PUNE")
            user.find(kind=ui.button, content="Swap").click()
            await asyncio.sleep(0.05)
            assert source.value == "PUNE" and destination.value == "NDLS"
            user.find(kind=ui.button, content="₹2,000").click()
            await asyncio.sleep(0.05)
            assert budget.value == 2000 and slider.value == 2000
            with client:
                budget.set_value(12000)
            assert budget.value == 12000
            user.find(kind=ui.switch, content="No Budget Limit").click()
            await asyncio.sleep(0.05)
            assert budget.value is None
            user.find(kind=ui.button, content="Tomorrow").click()
            user.find(kind=ui.button, content="₹500").click()
            user.find(kind=ui.button, content="Reset Filters").click()
            await asyncio.sleep(0.05)
            source, = user.find(kind=ui.select, content="Source station").elements
            budget, = user.find(kind=ui.number, content="Maximum budget (₹)").elements
            assert source.value == "PUNE" and budget.value is None
    asyncio.run(exercise())
