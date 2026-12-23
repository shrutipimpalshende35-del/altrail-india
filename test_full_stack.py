"""Exercise the production HTTP adapter against a temporary database."""

import asyncio

import httpx2
from nicegui import ui
from nicegui.testing import user_simulation
import pytest

from backend import auth
from backend.api import create_app
from database.db import connect
from database.importer import read_directory
from database.seed import DEMO_DIRECTORY, seed
from frontend.layout import render_application
from frontend.services import ApiClient, ApiError
from frontend.state import PlannerOptions


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "integration.db"
    assert seed(path).accepted == 70
    return path


def adapter(path):
    return ApiClient(transport=httpx2.ASGITransport(app=create_app(path)))


def query(**overrides):
    return PlannerOptions(**dict({
        "source": "NDLS", "destination": "CSMT", "journey_date": "2030-02-11",
    }, **overrides))


@pytest.mark.parametrize(("options", "expected"), [
    ({}, ["SYN01"]),
    ({"max_changes": 1, "budget": 900}, ["SYN02", "SYN03"]),
    ({"max_changes": 2, "budget": 830}, ["SYN02", "SYN05", "SYN06"]),
    ({"source": "PUNE", "destination": "NGP"}, ["SYN07"]),
    ({"max_changes": 1, "budget": 700}, []),
    ({"destination": "MAO"}, []),
    ({"max_duration": 11}, []),
    ({"preference": "Lowest fare"}, ["SYN02", "SYN05", "SYN06"]),
])
def test_adapter_calculates_routes(database, options, expected):
    async def exercise():
        client = adapter(database)
        result = await client.search(query(**options))
        assert "synthetic" in result["notice"].lower()
        assert (result["journeys"] != []) == bool(expected)
        if expected:
            assert [leg["train_code"] for leg in result["journeys"][0]["legs"]] == expected
            if expected == ["SYN07"]:
                assert result["journeys"][0]["legs"][0]["arrival"].startswith("2030-02-12")
            compare = await client.request("POST", "/journeys/compare", body={
                "request": result["request"], "keys": [result["journeys"][0]["key"]],
            })
            assert compare["journeys"][0] == result["journeys"][0]
        assert result["history_id"] is None
    asyncio.run(exercise())


def test_accounts_persist_through_new_adapter_and_api_instance(database):
    async def exercise():
        person = adapter(database)
        password = "Synthetic integration password"
        credentials = {"email": "owner@example.test", "password": password}
        await person.request("POST", "/auth/register", body={**credentials, "name": "Owner"})
        await person.login(**credentials)
        outcome = await person.search(query())
        await person.request("POST", "/saved", body={
            "history_id": outcome["history_id"], "journey_key": outcome["journeys"][0]["key"],
        })
        await person.request("PUT", "/preferences", body={"dark_mode": True, "preference": "Lowest fare"})
        await person.request("PATCH", "/auth/me", body={"name": "New Name"})
        await person.logout()
        restarted = adapter(database)
        assert (await restarted.login(**credentials))["name"] == "New Name"
        assert len(await restarted.request("GET", "/saved")) == 1
        assert len(await restarted.request("GET", "/history")) == 1
        assert (await restarted.request("GET", "/preferences"))["dark_mode"]
        other = adapter(database)
        await other.request("POST", "/auth/register", body={"email": "other@example.test", "name": "Other", "password": password})
        await other.login("other@example.test", password)
        assert not await other.request("GET", "/saved")
        with pytest.raises(ApiError, match="Administrator"):
            await other.request("GET", "/admin/records/stations")
        with connect(database, write=True) as connection:
            connection.execute("UPDATE sessions SET expires_at=0 WHERE user_id=?", (restarted.user["id"],))
        with pytest.raises(ApiError, match="expired"):
            await restarted.request("GET", "/history")
        assert restarted.user is None
    asyncio.run(exercise())


def test_registration_retry_and_six_character_login(database, monkeypatch):
    from frontend.accounts import account_form

    monkeypatch.delenv("ALTRAIL_ENV", raising=False)
    monkeypatch.delenv("ALTRAIL_PUBLIC_ORIGIN", raising=False)
    monkeypatch.delenv("ALTRAIL_PASSWORD_MIN_LENGTH", raising=False)

    async def exercise():
        api = adapter(database)
        await api.health()
        await api.request("POST", "/auth/register", body={
            "name": "Existing account", "email": "existing@example.test", "password": "abcdef",
        })
        signed_in = []

        async def on_login():
            signed_in.append(api.user)
            ui.label("Signed in successfully")

        @ui.refreshable
        def form(register=True):
            account_form(register=register, switch_form=lambda: form.refresh(not register),
                         api=api, on_login=on_login)

        def root():
            form()

        async with user_simulation(root) as user:
            await user.open("/")
            await user.should_see("Password must contain at least 6 characters.")
            await user.should_not_see("Password strength")
            fields = {field.label: field for field in user.find(kind=ui.input).elements}
            with user.client:
                fields["Name"].set_value("New learner")
                fields["Email"].set_value("existing@example.test")
                fields["Password"].set_value("abcdef")
                fields["Confirm password"].set_value("abcdef")
            user.find(kind=ui.checkbox).click()
            user.find("Create account").click()
            await user.should_see("An account already uses that email address. Sign in or use another email.", retries=50)
            assert fields["Password"].value == fields["Confirm password"].value == "abcdef"
            with user.client:
                fields["Email"].set_value("new@example.test")
            user.find("Create account").click()
            await user.should_see("Go to registration", retries=50)
            fields = {field.label: field for field in user.find(kind=ui.input).elements}
            with user.client:
                fields["Email"].set_value("new@example.test")
                fields["Password"].set_value("abcdef")
            user.find("Sign in").click()
            await user.should_see("Signed in successfully", retries=50)
            assert signed_in[0]["email"] == "new@example.test"
            assert fields["Password"].value == ""

    asyncio.run(exercise())


def test_authorized_ingestion_and_analytics(database):
    async def exercise():
        account = auth.register(database, "Admin", "admin@example.test", "Synthetic admin password", role="admin")
        client = adapter(database)
        await client.login(account.email, "Synthetic admin password")
        assert (await client.request("GET", "/admin/analytics"))["fare_distribution"] == []
        result = await client.search(query())
        assert result["journeys"]
        data = await client.request("GET", "/admin/analytics")
        top = result["journeys"][0]
        assert data["fare_distribution"] == [{"value": top["fare_paise"], "count": 1}]
        assert data["duration_distribution"] == [{"value": top["duration_minutes"], "count": 1}]
        assert sum(row["count"] for row in data["route_types"]) == 1
        tables = read_directory(DEMO_DIRECTORY)
        tables["stations"] += "\nZZZ,Integration Station,Example\n"
        assert (await client.request("POST", "/admin/imports", body={"tables": tables}))["errors"] == []
        assert (await client.stations("Integration"))[0]["code"] == "ZZZ"
        tables["stations"] += "ZZZ,Duplicate,Example\n"
        with pytest.raises(ApiError) as invalid:
            await client.request("POST", "/admin/imports", body={"tables": tables})
        assert invalid.value.status == 422 and invalid.value.data["errors"]
        assert len(await client.stations("Integration")) == 1
        assert all(row["code"] != "SYN01" for row in (await client.request("GET", "/trains", params={"station": "PUNE"}))["trains"])
    asyncio.run(exercise())


def test_connection_errors_are_helpful_and_have_no_fallback():
    async def exercise():
        async def offline(request):
            raise httpx2.ConnectError("internal diagnostic", request=request)
        client = ApiClient(transport=httpx2.MockTransport(offline))
        with pytest.raises(ApiError, match="backend is unavailable") as failure:
            await client.search(query())
        assert "internal diagnostic" not in str(failure.value)
    asyncio.run(exercise())


def test_nicegui_renders_database_results(database):
    async def exercise():
        def root():
            render_application(adapter(database))
        async with user_simulation(root) as user:
            await user.open("/")
            await user.should_see("Find My Journey")
            await user.should_not_see("Backend connected · Synthetic timetable")
            source, = user.find(kind=ui.select, content="Source station").elements
            destination, = user.find(kind=ui.select, content="Destination station").elements
            # Rendered controls carry station codes loaded by the production adapter.
            for _ in range(12):
                if "NDLS" in source.options:
                    break
                await asyncio.sleep(0.05)
            assert source.options["NDLS"] == "New Delhi (NDLS)"
            with user.client:
                source.set_value("NDLS")
                destination.set_value("CSMT")
            user.find("Journey date").type("2030-02-11")
            user.find("Find My Journey").click()
            await user.should_see("SYN01", retries=12)
            await user.should_see("Fastest", retries=12)
            user.find("View Journey").click()
            await user.should_see("Station timeline and estimated fare breakdown")
            user.find(kind=ui.button, content="Back to previous page").click()
            await user.should_see("Sort journeys")
            user.find(kind=ui.button, content="Back").click()
            await user.should_see("Intelligence Behind Every Journey.")
            source, = user.find(kind=ui.select, content="Source station").elements
            destination, = user.find(kind=ui.select, content="Destination station").elements
            assert (source.value, destination.value) == ("NDLS", "CSMT")
    asyncio.run(exercise())


def test_nicegui_sign_in_and_admin_catalogue(database):
    async def exercise():
        auth.register(database, "Fixture Admin", "ui-admin@example.test", "Synthetic admin password", role="admin")
        def root():
            render_application(adapter(database))
        async with user_simulation(root) as user:
            await user.open("/")
            user.find(marker="account-control").click()
            await user.should_see("Log in")
            user.find("Log in").click()
            await user.should_see(kind=ui.input, content="Email", retries=12)
            user.find("Email").type("ui-admin@example.test")
            user.find("Password").type("Synthetic admin password")
            user.find("Sign in").click()
            await user.should_see("Account Profile", retries=20)
            await user.should_see("Fixture Admin")
            user.find(kind=ui.button, content="Railway Administration").click()
            await user.should_see("Railway Administration")
            await user.should_see("Filter records", retries=20)
    asyncio.run(exercise())
