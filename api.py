"""Start with python -m uvicorn backend.api:app --host 127.0.0.1 --port 8081."""

from contextlib import asynccontextmanager
from collections import OrderedDict
from copy import deepcopy
from functools import lru_cache
from datetime import date, datetime
import json
import logging
from pathlib import Path
import sqlite3
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictInt, StringConstraints, model_validator

from database.db import DATABASE, connect, initialize
from . import admin, analytics, auth, catalog, user_data
from .journey_service import DATA_NOTICE, IMPORTED_NOTICE, InvalidSearch, group_passenger_results, imported_search, search, verified_example
from .models import CLASSES, RoutePreference, SearchRequest, StationCode, User
from .nationwide import progressive_search
from .railway_provider import attach_availability, live_status

Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9]{2,12}$")]
JourneyKey = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Record = dict[str, str | int | None]


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(StrictBody):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)


class Registration(Login):
    name: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(max_length=128)
    confirm_password: SecretStr | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.confirm_password is not None and self.password != self.confirm_password:
            raise ValueError("The passwords must match.")
        return self


class ProfileUpdate(StrictBody):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Preferences(StrictBody):
    travel_class: str = "Any class"
    preference: RoutePreference = RoutePreference.OVERALL
    dark_mode: bool = False

    @model_validator(mode="after")
    def check_class(self):
        if self.travel_class not in ("Any class", *CLASSES):
            raise ValueError("Choose a supported travel class.")
        return self


class Compare(StrictBody):
    request: SearchRequest
    keys: list[JourneyKey] = Field(min_length=1, max_length=3)


class Save(StrictBody):
    history_id: int = Field(gt=0)
    journey_key: JourneyKey


class Schedule(StrictBody):
    stops: list[Record] = Field(min_length=2, max_length=150)
    weekdays: list[StrictInt] = Field(min_length=1, max_length=7)


class CsvBundle(StrictBody):
    tables: dict[str, Annotated[str, Field(max_length=400_000)]] = Field(min_length=5, max_length=5)


class LegResult(StrictBody):
    train_code: str
    train_name: str
    service_date: date
    source: str
    destination: str
    departure: datetime
    arrival: datetime
    travel_class: str | None
    fare_paise: int | None
    source_name: str | None = None
    destination_name: str | None = None
    intermediate_stations: list[dict[str, str]] | None = None
    operating_weekdays: list[int] | None = None
    live_quote: dict | None = None


class NearbyResult(StrictBody):
    requested_source: str
    requested_destination: str
    source_distance_km: float | None
    destination_distance_km: float | None


class JourneyResult(StrictBody):
    key: JourneyKey
    legs: list[LegResult]
    duration_minutes: int
    onboard_minutes: int
    waiting_minutes: int
    changes: int
    fare_paise: int | None
    score: float
    reason: str
    dataset_notice: str | None = None
    budget_status: str | None = None
    nearby: NearbyResult | None = None
    availability_status: str | None = None
    live_fare_paise: int | None = None
    transfer_variations: list["JourneyResult"] = Field(default_factory=list)


class ComparisonResult(StrictBody):
    notice: str
    journeys: list[JourneyResult]


class EmptySearch(StrictBody):
    explanation: str
    alternative_dates: list[date]
    fare_filters_unavailable: bool = False


class SearchResult(ComparisonResult):
    request: SearchRequest
    truncated: bool
    candidate_count: int
    direct_count: int = 0
    connecting_count: int = 0
    distinct_direct_count: int = 0
    distinct_connecting_count: int = 0
    nearby_count: int = 0
    distinct_nearby_count: int = 0
    coverage_notes: list[str] = Field(default_factory=list)
    nearby_radius_searched_km: int = 0
    nearby_stations_checked: int = 0
    has_more_results: bool
    history_id: int | None
    empty_search: EmptySearch | None = None


def create_app(path: Path = DATABASE, *, dataset_name: str | None = None,
               timetable_path: Path | None = None, provider=None) -> FastAPI:
    timetable = timetable_path or path
    dataset_notice = IMPORTED_NOTICE if timetable_path else DATA_NOTICE
    search_cache = OrderedDict()
    cache_lock = Lock()

    def timetable_metadata():
        with connect(timetable, readonly=True) as connection:
            row = connection.execute("SELECT snapshot FROM timetable_import WHERE id=1").fetchone()
        if row is None:
            raise RuntimeError("Import the timetable before starting imported mode.")
        return json.loads(row[0])

    @lru_cache(maxsize=2)
    def routable_station_count(mtime_ns):
        with connect(timetable, readonly=True) as connection:
            return connection.execute("""SELECT count(DISTINCT station_code) FROM train_stops s
                    WHERE (s.arrival IS NULL OR s.departure IS NULL OR s.arrival<>s.departure)
                    AND EXISTS (SELECT 1 FROM service_days d WHERE d.train_code=s.train_code)""").fetchone()[0]

    @asynccontextmanager
    async def lifespan(_application):
        if timetable_path:
            timetable_metadata()
        initialize(path)
        yield

    application = FastAPI(title="ALTRAIL INDIA API", version="1.0", lifespan=lifespan)
    credentials = HTTPBearer(auto_error=False)

    @application.exception_handler(RequestValidationError)
    async def bad_input(_request, error):
        # The default error payload can echo the submitted input.
        details = []
        for item in error.errors():
            message = item["msg"]
            field = item["loc"][-1] if item["loc"] else None
            if field in ("password", "confirm_password") and item["type"] == "too_long":
                label = "Password" if field == "password" else "Confirm password"
                message = f"{label} must contain no more than 128 characters."
            details.append({"loc": item["loc"], "msg": message})
        return JSONResponse(status_code=422, content={"detail": details})

    @application.exception_handler(sqlite3.IntegrityError)
    async def constraint_error(_request, _error):
        return JSONResponse(status_code=409, content={"detail": "The change conflicts with referenced or existing records."})

    @application.exception_handler(sqlite3.OperationalError)
    async def database_unavailable(_request, error):
        logging.getLogger(__name__).warning("SQLite operation unavailable (code %s)", getattr(error, "sqlite_errorcode", None))
        return JSONResponse(status_code=503, content={"detail": "The timetable database is unavailable."})

    def token(request: Request, data: Annotated[HTTPAuthorizationCredentials | None, Depends(credentials)]) -> str | None:
        if data and 20 <= len(data.credentials) <= 128:
            return data.credentials
        if "Authorization" in request.headers:
            raise HTTPException(401, "Authentication required.", headers={"WWW-Authenticate": "Bearer"})
        return None

    def optional_user(value: Annotated[str | None, Depends(token)]) -> User | None:
        if value is None:
            return None
        try:
            return auth.session_user(path, value)
        except auth.AuthenticationError as error:
            raise HTTPException(401, str(error), headers={"WWW-Authenticate": "Bearer"}) from error

    def signed_in(user: Annotated[User | None, Depends(optional_user)]) -> User:
        if user is None:
            raise HTTPException(401, "Authentication required.", headers={"WWW-Authenticate": "Bearer"})
        return user

    def administrator(user: Annotated[User, Depends(signed_in)]) -> User:
        if user.role != "admin":
            raise HTTPException(403, "Administrator access required.")
        return user

    def search_or_422(request, *, include_empty_details=False):
        try:
            if timetable_path:
                stamp = timetable.stat()
                cache_key = (stamp.st_mtime_ns, stamp.st_size, request.model_dump_json(), include_empty_details)
                with cache_lock:
                    cached = search_cache.get(cache_key)
                    if cached is None and not include_empty_details:
                        complete_key = (*cache_key[:-1], True)
                        candidate = search_cache.get(complete_key)
                        if candidate and candidate[1]["journeys"]:
                            cached, cache_key = candidate, complete_key
                    if cached and monotonic() - cached[0] < 120:
                        search_cache.move_to_end(cache_key)
                        return deepcopy(cached[1])
                with connect(timetable, readonly=True) as connection:
                    result = progressive_search(connection, request, include_empty_details=include_empty_details)
                if not result["truncated"]:
                    with cache_lock:
                        search_cache[cache_key] = (monotonic(), deepcopy(result))
                        search_cache.move_to_end(cache_key)
                        while len(search_cache) > 6:
                            search_cache.popitem(last=False)
                return result
            return group_passenger_results(search(path, request, include_empty_details=include_empty_details))
        except InvalidSearch as error:
            raise HTTPException(422, str(error)) from error

    @application.get("/health")
    def health():
        with connect(timetable, readonly=bool(timetable_path)) as connection:
            connection.execute("SELECT 1 FROM stations LIMIT 1").fetchone()
            has_fares = bool(connection.execute("SELECT 1 FROM fares LIMIT 1").fetchone()) if timetable_path else None
        result = {"status": "ok", "service": "altrail-india-backend", "dataset_notice": dataset_notice,
                  "dataset_mode": "imported" if timetable_path else "synthetic",
                  "password_min_length": auth.password_minimum()}
        if timetable_path:
            report = timetable_metadata()
            result["dataset"] = {key: report[key] for key in ("source", "revision", "collection_date", "imported_at", "status", "counts")}
            if "station_directory" in report:
                result["dataset"]["station_directory"] = report["station_directory"]
            result["routable_stations"] = routable_station_count(timetable.stat().st_mtime_ns)
            result["has_verified_fares"] = has_fares
        result["live_provider_available"] = bool(timetable_path and provider is not None)
        if dataset_name:
            result["dataset_name"] = dataset_name
        return result

    @application.get("/railway/live")
    def railway_live():
        return live_status(provider if timetable_path else None)

    @application.get("/stations")
    def station_list(q: str = Query("", max_length=120), limit: int = Query(50, ge=1, le=100),
                     offset: int = Query(0, ge=0)):
        if timetable_path:
            from database.railway_import import STATION_ALIASES
            q = STATION_ALIASES.get(q.strip().upper(), q)
        return catalog.stations(timetable, q, limit, offset, readonly=bool(timetable_path))

    @application.get("/journeys/example")
    def journey_example():
        if timetable_path:
            with connect(timetable, readonly=True) as connection:
                example = verified_example(connection)
            if example:
                return example
        raise HTTPException(404, "No verified example is available in this dataset.")

    @application.get("/trains")
    def train_list(q: str = Query("", max_length=120), limit: int = Query(50, ge=1, le=100),
                   station: StationCode | None = None):
        return {"notice": dataset_notice,
                "trains": catalog.trains(timetable, q, limit, station, readonly=bool(timetable_path))}

    @application.get("/trains/{code}/schedule")
    def train_schedule(code: Code):
        schedule = catalog.timetable(timetable, code, imported=bool(timetable_path))
        if schedule is None:
            raise HTTPException(404, "Train does not exist.")
        return {"notice": dataset_notice, "train": schedule,
                "fares": catalog.fare_catalog(timetable, code, readonly=bool(timetable_path))}

    @application.get("/trains/{code}/fares")
    def train_fares(code: Code, source: StationCode, destination: StationCode):
        return {"notice": dataset_notice,
                "fares": catalog.estimated_fares(timetable, code, source, destination, readonly=bool(timetable_path))}

    @application.post("/journeys/search", response_model=SearchResult)
    async def journey_search(request: SearchRequest, user: Annotated[User | None, Depends(optional_user)]):
        if user:
            settings = user_data.preferences(path, user.id)
            stored_defaults = {key: settings[key] for key in ("travel_class", "preference")
                               if key not in request.model_fields_set}
            if timetable_path and "travel_class" in stored_defaults:
                with connect(timetable, readonly=True) as connection:
                    if not connection.execute("SELECT 1 FROM fares LIMIT 1").fetchone():
                        stored_defaults.pop("travel_class")
            request = SearchRequest.model_validate({**request.model_dump(), **stored_defaults})
        result = await run_in_threadpool(search_or_422, request, include_empty_details=True)
        if timetable_path:
            await attach_availability(result, request, provider)
        result["request"] = request
        mode = "imported" if timetable_path else "synthetic"
        result["history_id"] = user_data.record_search(path, user.id, request, result, mode=mode) if user else None
        return result

    @application.post("/journeys/compare", response_model=ComparisonResult)
    async def compare_journeys(body: Compare):
        if len(set(body.keys)) != len(body.keys):
            raise HTTPException(422, "Choose distinct journeys.")
        result = await run_in_threadpool(search_or_422, body.request)
        if timetable_path:
            await attach_availability(result, body.request, provider)
        by_key = {journey["key"]: journey for group in result["journeys"]
                  for journey in (group, *group["transfer_variations"])}
        if not all(key in by_key for key in body.keys):
            raise HTTPException(404, "One or more journeys are unavailable for this search.")
        return {"notice": dataset_notice, "journeys": [by_key[key] for key in body.keys]}

    @application.post("/auth/register", status_code=201, response_model=User)
    def register(body: Registration):
        try:
            return auth.register(path, body.name, body.email, body.password.get_secret_value())
        except auth.DuplicateEmailError as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @application.post("/auth/login")
    def login(body: Login, response: Response):
        try:
            user, value, expiration = auth.login(path, body.email, body.password.get_secret_value())
        except auth.AuthenticationError as error:
            raise HTTPException(401, str(error)) from error
        response.headers["Cache-Control"] = "no-store"
        return {"user": user, "access_token": value, "token_type": "bearer", "expires_at": expiration}

    @application.get("/auth/me", response_model=User)
    def profile(user: Annotated[User, Depends(signed_in)]):
        return user

    @application.patch("/auth/me", response_model=User)
    def update_profile(body: ProfileUpdate, user: Annotated[User, Depends(signed_in)]):
        return user_data.update_name(path, user, body.name)

    @application.post("/auth/logout", status_code=204)
    def logout(user: Annotated[User, Depends(signed_in)], value: Annotated[str | None, Depends(token)]):
        auth.logout(path, value)
        return Response(status_code=204)

    @application.get("/history")
    def history(user: Annotated[User, Depends(signed_in)]):
        return user_data.history(path, user.id)

    @application.delete("/history")
    def clear_history(user: Annotated[User, Depends(signed_in)]):
        return {"removed": user_data.clear_history(path, user.id)}

    @application.get("/saved")
    def saved(user: Annotated[User, Depends(signed_in)]):
        return user_data.saved_journeys(path, user.id)

    @application.post("/saved", status_code=201)
    def save(body: Save, user: Annotated[User, Depends(signed_in)]):
        saved_id = user_data.save_journey(path, user.id, body.history_id, body.journey_key)
        if saved_id is None:
            raise HTTPException(404, "Search or journey not found.")
        return {"id": saved_id}

    @application.delete("/saved/{saved_id}", status_code=204)
    def remove(saved_id: int, user: Annotated[User, Depends(signed_in)]):
        if not user_data.remove_saved(path, user.id, saved_id):
            raise HTTPException(404, "Saved journey not found.")
        return Response(status_code=204)

    @application.get("/preferences")
    def preferences(user: Annotated[User, Depends(signed_in)]):
        return user_data.preferences(path, user.id)

    @application.put("/preferences")
    def save_preferences(body: Preferences, user: Annotated[User, Depends(signed_in)]):
        return user_data.save_preferences(path, user.id, body.model_dump(mode="json"))

    @application.get("/admin/imports")
    def imports(actor: Annotated[User, Depends(administrator)]):
        if timetable_path:
            return timetable_metadata()
        return admin.logs(path, actor)

    def require_demo_admin():
        if timetable_path:
            raise HTTPException(409, "Imported snapshots are managed by the offline importer.")

    @application.post("/admin/imports")
    def import_csv(body: CsvBundle, actor: Annotated[User, Depends(administrator)]):
        require_demo_admin()
        summary = admin.import_csv(path, actor, body.tables)
        return JSONResponse(status_code=422 if summary.errors else 200, content={
            "accepted": summary.accepted, "rejected": summary.rejected, "errors": list(summary.errors),
        })

    @application.put("/admin/schedules/{code}")
    def update_schedule(code: Code, body: Schedule, actor: Annotated[User, Depends(administrator)]):
        require_demo_admin()
        try:
            admin.set_schedule(path, actor, code, body.stops, body.weekdays)
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return {"updated": True}

    def manage_record(table, body, actor, operation):
        require_demo_admin()
        try:
            found = admin.change_record(path, actor, table, body, operation)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if not found:
            raise HTTPException(404, "Record not found.")
        return {"operation": operation}

    @application.get("/admin/records/{table}")
    def get_records(table: str, actor: Annotated[User, Depends(administrator)]):
        require_demo_admin()
        try:
            return admin.records(path, actor, table)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @application.post("/admin/records/{table}", status_code=201)
    def add_record(table: str, body: Record, actor: Annotated[User, Depends(administrator)]):
        return manage_record(table, body, actor, "insert")

    @application.put("/admin/records/{table}")
    def update_record(table: str, body: Record, actor: Annotated[User, Depends(administrator)]):
        return manage_record(table, body, actor, "update")

    @application.delete("/admin/records/{table}")
    def delete_record(table: str, body: Record, actor: Annotated[User, Depends(administrator)]):
        return manage_record(table, body, actor, "delete")

    @application.get("/admin/analytics")
    def analytics_overview(actor: Annotated[User, Depends(administrator)]):
        return analytics.overview(path, imported=bool(timetable_path))

    return application


app = create_app()


def imported_app():
    from database.railway_import import TIMETABLE_DB
    return create_app(timetable_path=TIMETABLE_DB, dataset_name="Imported timetable snapshot")
