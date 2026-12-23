"""Frontend boundary for the future journey search service."""

from decimal import Decimal, ROUND_HALF_UP
import logging
import os
from typing import Protocol
from urllib.parse import urlsplit

import httpx2

from .state import PlannerOptions

DEFERRED_MESSAGE = "Route calculation is coming in a later phase. Your selections are ready for the demonstration."


class SearchService(Protocol):
    async def submit(self, request: PlannerOptions) -> str:
        """Return a status message for a validated journey request."""


class DisconnectedSearchService:
    async def submit(self, request: PlannerOptions) -> str:
        """Acknowledge the request without fetching or generating journeys."""
        return DEFERRED_MESSAGE


class ApiError(Exception):
    def __init__(self, message: str, status: int = 0, data: dict | None = None):
        super().__init__(message)
        self.status = status
        self.data = data or {}


class ApiClient:
    """One server-side client identity per NiceGUI page."""

    def __init__(self, base_url=None, *, transport=None, browser_id=None, registry=None):
        self.base_url = (base_url or os.environ.get("ALTRAIL_BACKEND_URL", "http://127.0.0.1:8081")).rstrip("/")
        url = urlsplit(self.base_url)
        if (url.scheme not in ("http", "https") or not url.hostname or url.username or url.password
                or url.query or url.fragment or (url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1", "::1"))):
            raise ValueError("Use a loopback HTTP URL or an HTTPS backend URL.")
        self.transport = transport
        self.browser_id, self.registry = browser_id, registry
        self._token = None
        self.user = None
        self.on_expired = None
        self.dataset = {}
        self.station_cities = {}

    def clear_identity(self):
        if self.registry is not None and self._token:
            self.registry.forget(self.browser_id, self._token)
        self._token = self.user = None

    async def restore(self):
        if self.registry is None:
            return
        self._token = self.registry.get(self.browser_id)
        if self._token:
            try:
                self.user = await self.request("GET", "/auth/me")
            except ApiError:
                # A failed network verification cannot establish an identity.
                # Keep the registry entry on transient failures so reload can retry.
                self._token = None

    async def request(self, method, path, *, params=None, body=None):
        if self._token and self.registry is not None and self.registry.get(self.browser_id) != self._token:
            self.clear_identity()
            if self.on_expired:
                self.on_expired()
            raise ApiError("Your session expired or changed in another tab. Sign in again.", 401)
        headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}
        try:
            timeout = 40 if path in ("/journeys/search", "/journeys/compare", "/journeys/example") else 12
            async with httpx2.AsyncClient(base_url=self.base_url, timeout=httpx2.Timeout(timeout, connect=3),
                                         transport=self.transport, trust_env=False) as client:
                response = await client.request(method, path, params=params, json=body, headers=headers)
        except httpx2.TimeoutException as error:
            logging.getLogger(__name__).warning("Backend request timed out")
            raise ApiError("The backend took too long to respond. Please try again.") from error
        except httpx2.RequestError as error:
            logging.getLogger(__name__).warning("Backend connection failed (%s)", type(error).__name__)
            raise ApiError("The backend is unavailable. Start the backend and try again.") from error
        if response.status_code == 204:
            return None
        if response.status_code >= 500:
            logging.getLogger(__name__).warning("Backend returned HTTP %s", response.status_code)
            raise ApiError("The backend or database is unavailable. Please try again.", response.status_code)
        try:
            payload = response.json()
        except ValueError as error:
            raise ApiError("The backend returned an unexpected response.", response.status_code) from error
        if response.is_error:
            if response.status_code == 401 and self._token and path != "/auth/login":
                self.clear_identity()
                if self.on_expired:
                    self.on_expired()
                raise ApiError("Your session expired. Sign in again.", 401)
            detail = payload.get("detail") if isinstance(payload, dict) else None
            if isinstance(detail, list):
                detail = "; ".join(
                    f"{item['loc'][-1]}: {item['msg']}" for item in detail if item.get("loc") and item.get("msg")
                )
            raise ApiError(detail or "The backend rejected this request.", response.status_code,
                           payload if isinstance(payload, dict) else None)
        return payload

    async def health(self):
        self.dataset = await self.request("GET", "/health")
        return self.dataset

    @property
    def imported(self):
        return self.dataset.get("dataset_mode") == "imported"

    @property
    def timetable_only(self):
        return self.imported and self.dataset.get("has_verified_fares") is False

    async def station_matches(self, query=""):
        rows = await self.request("GET", "/stations", params={"q": query.strip()[:120], "limit": 50})
        self.station_cities.update({row["code"]: row.get("city", "") for row in rows})
        return rows

    async def stations(self, query=""):
        result = []
        while True:
            batch = await self.request("GET", "/stations", params={"q": query, "limit": 100, "offset": len(result)})
            result.extend(batch)
            if len(batch) < 100:
                return result

    async def login(self, email, password):
        result = await self.request("POST", "/auth/login", body={"email": email, "password": password})
        self._token, self.user = result["access_token"], result["user"]
        if self.registry is not None:
            self.registry.put(self.browser_id, self._token, result["expires_at"])
        return self.user

    async def logout(self):
        try:
            await self.request("POST", "/auth/logout")
        finally:
            self.clear_identity()

    async def search(self, options):
        return await self.request("POST", "/journeys/search", body=search_payload(options, imported=self.imported))


def search_payload(options: PlannerOptions, *, imported=True) -> dict:
    def scaled(value, factor):
        return int((Decimal(str(value)) * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    automatic = options.automatic_alternatives
    result = {"source": options.source, "destination": options.destination, "journey_date": options.journey_date,
              "travel_class": options.travel_class, "preference": options.preference,
              "automatic_alternatives": automatic,
              "source_city": automatic and imported and options.source_city,
              "destination_city": automatic and imported and options.destination_city,
              "nearby_alternatives": automatic and imported and options.nearby_alternatives, "nearby_radius_km": options.nearby_radius_km,
              "check_availability": options.check_availability, "availability_class": options.availability_class,
              "reservation_quota": options.reservation_quota}
    for field, value in (
        ("budget_paise", scaled(options.budget, 100) if options.budget is not None else None),
        ("max_changes", 0 if not automatic else int(options.max_changes) if options.max_changes is not None else None),
        ("min_transfer_minutes", int(options.min_transfer) if options.min_transfer is not None else None),
        ("max_duration_minutes", scaled(options.max_duration, 60) if options.max_duration is not None else None),
    ):
        if value is not None:
            result[field] = value
    return result


def planner_from_request(request: dict) -> PlannerOptions:
    budget = request.get("budget_paise")
    duration = request.get("max_duration_minutes")
    automatic = request.get("automatic_alternatives") is not False
    return PlannerOptions(
        source=request["source"], destination=request["destination"], journey_date=request["journey_date"],
        preference=request["preference"], travel_class=request["travel_class"],
        budget=None if budget is None else budget / 100, max_changes=request.get("max_changes") if automatic else None,
        min_transfer=request.get("min_transfer_minutes"), max_duration=None if duration is None else duration / 60,
        automatic_alternatives=automatic,
        source_city=request.get("source_city", True) if automatic else True,
        destination_city=request.get("destination_city", True) if automatic else True,
        nearby_alternatives=request.get("nearby_alternatives", True) if automatic else True,
        nearby_radius_km=request.get("nearby_radius_km", 100),
        check_availability=request.get("check_availability", False), availability_class=request.get("availability_class", "Sleeper"),
        reservation_quota=request.get("reservation_quota", "GN"),
    )
