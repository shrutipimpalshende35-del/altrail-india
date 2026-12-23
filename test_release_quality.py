"""Focused regressions for release sessions, safety, and the expanded timetable."""

import asyncio

import httpx2
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from nicegui import app
from nicegui.testing import user_simulation
from starlette.middleware.sessions import SessionMiddleware

from backend.auth import register, verify_password
from backend.api import create_app
from backend.journey_service import search
from backend.models import SearchRequest
from database.db import connect
from database.seed import seed
from frontend.browser_session import BrowserSessions, SameOrigin, browser_settings
from frontend.layout import render_application
from frontend.services import ApiClient
from research.expanded_dataset import seed_expanded


def test_cookie_flags_and_origin_policy(monkeypatch):
    monkeypatch.setenv("ALTRAIL_PUBLIC_ORIGIN", "https://trains.example.test")
    monkeypatch.setenv("ALTRAIL_SESSION_SECRET", "test-only-signing-key-for-cookie-settings")
    origins, secret, settings = browser_settings()
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key=secret, **settings)
    app.add_middleware(SameOrigin, origins=origins)

    @app.get("/")
    def load(request: Request):
        request.session["id"] = "test-browser-id"
        return {"ok": True}

    @app.post("/save")
    def accept(request: Request):
        return {"session": request.session.get("id")}

    with TestClient(app, base_url=origins[0]) as client:
        cookie = client.get("/").headers["set-cookie"].lower()
        assert cookie.startswith("__host-altrail_session=")
        assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie
        assert client.post("/save", headers={"Origin": origins[0]}).json()["session"] == "test-browser-id"
        assert client.post("/save", headers={"Origin": "https://unrelated.example.test"}).status_code == 403
        assert client.post("/save").status_code == 403


def test_registry_expiry_and_old_tab_cannot_clear_replacement(monkeypatch):
    from frontend import browser_session
    monkeypatch.setattr(browser_session.time, "time", lambda: 100)
    registry = BrowserSessions()
    registry.put("browser", "old", 101)
    registry.put("browser", "new", 150)
    registry.forget("browser", "old")
    assert registry.get("browser") == "new"
    monkeypatch.setattr(browser_session.time, "time", lambda: 150)
    assert registry.get("browser") is None


def test_signed_browser_session_restores_and_logout_revokes(tmp_path):
    db = tmp_path / "test.db"
    seed(db)
    register(db, "Reload Fixture", "reload@example.test", "Isolated test password")

    async def exercise():
        registry = BrowserSessions()

        async def root():
            backend = httpx2.ASGITransport(app=create_app(db))
            api = ApiClient(transport=backend, browser_id=app.storage.browser["id"], registry=registry)
            await api.restore()
            render_application(api)

        async with user_simulation(root) as user:
            await user.open("/")
            user.find(marker="account-control").click()
            await user.should_see("Log in")
            user.find("Log in").click()
            await user.should_see("Email", retries=12)
            user.find("Email").type("reload@example.test")
            user.find("Password").type("Isolated test password")
            user.find("Sign in").click()
            await user.should_see("Account Profile", retries=20)
            first_cookie = user.http_client.cookies.get("session")
            assert first_cookie and all(entry.token not in first_cookie for entry in registry.entries.values())
            await user.open("/")
            await user.should_see("Reload Fixture", retries=12)
            user.find(marker="account-control").click()
            await user.should_see("Sign out")
            user.find("Sign out").click()
            await user.should_see("Guest Profile", retries=12)
            await user.open("/")
            await user.should_see("Guest")
            assert registry.entries == {}

    asyncio.run(exercise())
    with connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0


def test_expanded_dataset_four_boardings_and_db_integrity(tmp_path):
    db = tmp_path / "expanded.db"
    assert not seed_expanded(db).errors
    assert seed_expanded(db).accepted == 0
    with connect(db) as connection:
        assert connection.execute("SELECT count(*) FROM stations").fetchone()[0] == 50
        assert connection.execute("SELECT count(*) FROM trains").fetchone()[0] == 100
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not connection.execute("PRAGMA foreign_key_check").fetchall()
    request = {"source": "X101", "destination": "X105", "journey_date": "2030-02-11"}
    rows = search(db, SearchRequest(**request, max_changes=3))["journeys"]
    assert len(rows) == 1 and rows[0]["changes"] == 3
    assert (rows[0]["fare_paise"], rows[0]["duration_minutes"], rows[0]["waiting_minutes"]) == (80_000, 210, 90)
    assert not search(db, SearchRequest(**request, max_changes=2))["journeys"]


def test_corrupt_hash_returns_failure():
    assert not verify_password("test only", "invalid")
    assert not verify_password("test only", "scrypt-v1$00$00")
