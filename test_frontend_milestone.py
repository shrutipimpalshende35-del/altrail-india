import asyncio
from datetime import date, timedelta

import pytest
from nicegui import ui
from nicegui.testing import user_simulation

from frontend.accounts import validate_registration
from frontend.admin import initial_tables, parse_import
from frontend.components import approved_logo
from frontend.demo_data import JOURNEYS
from frontend.journeys import select_journeys
from frontend.layout import render_application
from frontend.state import PlannerOptions, SessionState, validate_search


@pytest.mark.parametrize(("field", "value", "message"), [
    ("budget", -1, "Maximum budget"),
    ("budget", float("inf"), "Maximum budget"),
    ("max_changes", 1.5, "Maximum train changes"),
    ("min_transfer", -2, "Minimum transfer time"),
    ("max_duration", 0, "Maximum journey duration"),
    ("journey_date", "2030-02-30", "valid journey date"),
    ("journey_date", "2029-12-31", "future date"),
    ("source", "unknown", "Choose a source station"),
])
def test_invalid_advanced_search(field, value, message):
    options = PlannerOptions(source="NDLS", destination="PUNE", journey_date="2030-01-01")
    setattr(options, field, value)
    assert message in validate_search(options, today=date(2030, 1, 1))


def test_demo_route_order_filters_and_overnight_metrics():
    assert [journey.key for journey in select_journeys(JOURNEYS.values(), order="Lowest fare")] == [
        "pune", "night", "direct", "late",
    ]
    assert [journey.key for journey in select_journeys(JOURNEYS.values(), budget=1500, max_wait=25)] == ["night"]
    assert [journey.key for journey in select_journeys(JOURNEYS.values(), changes=0)] == ["direct", "late"]
    assert JOURNEYS["pune"].duration == 1040
    assert JOURNEYS["pune"].transfers == (45,)
    assert JOURNEYS["late"].fare is None


def test_state_snapshots_and_comparison_limit():
    first, second = SessionState(), SessionState()
    first.planner.source = "NDLS"
    first.remember_search()
    first.planner.source = "CSMT"
    assert first.history[0].source == "NDLS"
    for key in ("direct", "pune", "night"):
        first.add_to_comparison(key)
    assert "already selected" in first.add_to_comparison("pune")
    assert "up to three" in first.add_to_comparison("late")
    first.comparison.remove("pune")
    assert first.add_to_comparison("late") == "Journey added to comparison."
    assert len(first.comparison) == 3
    assert not second.comparison and not second.history and not second.saved


@pytest.mark.parametrize(("fields", "message"), [
    (("", "demo@example.com", "sample123", "sample123", True), "name"),
    (("Demo", "invalid", "sample123", "sample123", True), "email"),
    (("Demo", "demo@example.com", "short", "short", True), "password must contain at least 6 characters."),
    (("Demo", "demo@example.com", "a" * 129, "a" * 129, True), "password must contain no more than 128 characters."),
    (("Demo", "demo@example.com", "abcdef", "a" * 129, True), "confirm password must contain no more than 128 characters."),
    (("Demo", "demo@example.com", "a" * 128, "a" * 128, True), None),
    (("Demo", "demo@example.com", "sample123", "different", True), "must match"),
    (("Demo", "demo@example.com", "sample123", "sample123", False), "acknowledge"),
    (("Demo", "demo@example.com", "sample123", "sample123", True), None),
])
def test_registration_validation(fields, message):
    error = validate_registration(*fields)
    if message is None:
        assert error is None
    else:
        assert error is not None and message in error.lower()


def test_csv_validation_leaves_original_records_intact():
    tables = initial_tables()
    before = len(tables["Stations"])
    with pytest.raises(ValueError, match="unique"):
        parse_import("Stations", "code,name\nZZZ,Sample\nNDLS,Duplicate", tables)
    assert len(tables["Stations"]) == before
    assert parse_import("Stations", "code,name\nZZZ,Sample", tables) == [{"code": "ZZZ", "name": "Sample"}]


def test_brand_reference_does_not_become_the_logo():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(dir=".venv") as folder:
        directory = Path(folder)
        (directory / "brand_reference.png").touch()
        assert approved_logo(directory) is None
        individual = directory / "logo-on-dark.png"
        individual.touch()
        assert approved_logo(directory) == individual


def test_preview_details_comparison_and_saved_actions():
    async def exercise():
        async with user_simulation(render_application) as user:
            await user.open("/")
            user.find("Open demo preview").click()
            await user.should_see("Direct routes")
            await user.should_see("Alternative routes")
            user.find("View Journey").click()
            await user.should_see("Station timeline and fare breakdown")
            with user.scope(marker="page-content"):
                user.find("Compare Route").click()
                user.find("Save Journey").click()
            user.find("Open comparison").click()
            await user.should_see("Remove Demo Western Express")
            user.find("Remove Demo Western Express").click()
            await user.should_see("No journeys selected")
            user.find("Saved Journeys").click()
            await user.should_see("Demo Western Express")
            user.find(kind=ui.button, content="Remove").click()
            await user.should_see("No saved journeys")

    asyncio.run(exercise())


def test_advanced_filters_reset_and_empty_new_session():
    async def exercise():
        async with user_simulation(render_application) as user:
            client = await user.open("/")
            user.find(kind=ui.button, content="Plan Journey").click()
            await user.should_see(marker="planner-advanced")
            next(iter(user.find(marker="planner-advanced").elements)).set_value(True)
            source, = user.find(kind=ui.select, content="Source station").elements
            destination, = user.find(kind=ui.select, content="Destination station").elements
            maximum_budget, = user.find(kind=ui.number, content="Maximum budget (₹)").elements
            with client:
                source.set_value("NDLS")
                destination.set_value("PUNE")
                maximum_budget.set_value(-10)
            user.find("Journey date").type((date.today() + timedelta(days=10)).isoformat())
            user.find("Find My Journey").click()
            await user.should_see("Maximum budget must be greater than zero.")
            source.mark("previous-source")
            user.find("Reset planner").click()
            await user.should_not_see(marker="previous-source")
            source, = user.find(kind=ui.select, content="Source station").elements
            assert source.value is None
            user.find("Dark mode").click()
            await user.open("/")
            mode, = user.find(ui.dark_mode).elements
            assert mode.value is False
            user.find(marker="account-control").click()
            await user.should_see("Guest Profile")
            user.find(kind=ui.button, content="Dashboard").click()
            await user.should_see("No recent journeys yet")

    asyncio.run(exercise())
