"""Private search history, immutable saved snapshots and user preferences."""

import json

from database.db import connect
from .models import User


def update_name(path, user: User, name: str) -> User:
    with connect(path, write=True) as connection:
        connection.execute("UPDATE users SET name=? WHERE id=?", (name, user.id))
    return User(user.id, name, user.email, user.role)


def record_search(path, owner: int, request, outcome: dict, *, mode="synthetic") -> int:
    first = next(iter(outcome["journeys"]), {})
    with connect(path, write=True) as connection:
        return connection.execute(
            """INSERT INTO search_history(user_id, source, destination, preference, request_json, results_json,
                   fare_paise, duration_minutes, changes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (owner, request.source, request.destination, request.preference,
             json.dumps({**request.model_dump(mode="json"), "dataset_mode": mode}),
             json.dumps(outcome["journeys"]), first.get("fare_paise"), first.get("duration_minutes"),
             first.get("changes")),
        ).lastrowid


def history(path, owner: int) -> list[dict]:
    with connect(path) as connection:
        records = []
        for row in connection.execute(
            "SELECT id, created_at, request_json FROM search_history WHERE user_id=? ORDER BY id DESC LIMIT 100",
            (owner,),
        ):
            request = json.loads(row["request_json"])
            mode = request.pop("dataset_mode", "synthetic")
            records.append(dict(id=row["id"], created_at=row["created_at"], request=request, dataset_mode=mode))
        return records


def clear_history(path, owner: int) -> int:
    with connect(path, write=True) as connection:
        return connection.execute("DELETE FROM search_history WHERE user_id=?", (owner,)).rowcount


def save_journey(path, owner: int, history_id: int, journey_key: str) -> int | None:
    with connect(path, write=True) as connection:
        row = connection.execute(
            "SELECT results_json FROM search_history WHERE id=? AND user_id=?", (history_id, owner),
        ).fetchone()
        if row is None:
            return None
        snapshot = next((item for group in json.loads(row["results_json"])
                         for item in (group, *group.get("transfer_variations", []))
                         if item["key"] == journey_key), None)
        if snapshot is None:
            return None
        connection.execute(
            """INSERT INTO saved_journeys(user_id, journey_key, snapshot_json) VALUES (?, ?, ?)
               ON CONFLICT(user_id, journey_key) DO NOTHING""", (owner, journey_key, json.dumps(snapshot)),
        )
        return connection.execute(
            "SELECT id FROM saved_journeys WHERE user_id=? AND journey_key=?", (owner, journey_key),
        ).fetchone()[0]


def saved_journeys(path, owner: int) -> list[dict]:
    with connect(path) as connection:
        return [dict(id=row["id"], created_at=row["created_at"], snapshot=json.loads(row["snapshot_json"]))
                for row in connection.execute(
                    "SELECT * FROM saved_journeys WHERE user_id=? ORDER BY id DESC LIMIT 100", (owner,)
                )]


def remove_saved(path, owner: int, saved_id: int) -> bool:
    with connect(path, write=True) as connection:
        return bool(connection.execute("DELETE FROM saved_journeys WHERE id=? AND user_id=?", (saved_id, owner)).rowcount)


def preferences(path, owner: int) -> dict:
    with connect(path) as connection:
        row = connection.execute(
            "SELECT travel_class, preference, dark_mode FROM user_preferences WHERE user_id=?", (owner,),
        ).fetchone()
        if row:
            return dict(travel_class=row["travel_class"], preference=row["preference"], dark_mode=bool(row["dark_mode"]))
        return dict(travel_class="Any class", preference="Best overall", dark_mode=False)


def save_preferences(path, owner: int, settings: dict) -> dict:
    with connect(path, write=True) as connection:
        connection.execute(
            """INSERT INTO user_preferences(user_id, travel_class, preference, dark_mode) VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET travel_class=excluded.travel_class,
               preference=excluded.preference, dark_mode=excluded.dark_mode, updated_at=CURRENT_TIMESTAMP""",
            (owner, settings["travel_class"], settings["preference"], settings["dark_mode"]),
        )
        return settings
