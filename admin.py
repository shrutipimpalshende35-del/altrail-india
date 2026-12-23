"""Role-gated timetable maintenance with whole-dataset validation."""

from database.db import connect
from database.importer import FIELDS, KEYS, import_bundle, insert_rows, normalize_row, row_key, snapshot, validate_dataset

MUTABLE_TABLES = ("stations", "trains", "fares")


def require_admin(actor) -> None:
    if actor.role != "admin":
        raise PermissionError("Administrator access required.")


def logs(path, actor):
    require_admin(actor)
    with connect(path) as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM import_logs ORDER BY id DESC LIMIT 100")]


def records(path, actor, table):
    require_admin(actor)
    if table not in FIELDS:
        raise ValueError("Unknown railway table.")
    with connect(path) as connection:
        return [dict(row) for row in connection.execute(
            f"SELECT {', '.join(FIELDS[table])} FROM {table} ORDER BY {', '.join(KEYS[table])} LIMIT 500"
        )]


def import_csv(path, actor, contents):
    require_admin(actor)
    return import_bundle(contents, path=path, source="admin CSV bundle", actor_id=actor.id)


def change_record(path, actor, table, values, operation: str) -> bool:
    require_admin(actor)
    if table not in MUTABLE_TABLES:
        raise ValueError("Use stations, trains, or fares. Edit stops and weekdays with the schedule endpoint.")
    # Delete requests supply the same identifying fields. Remaining fields are ignored for deletion.
    fields = FIELDS[table]
    keys = KEYS[table]
    normalized = normalize_row(table, values)
    where = " AND ".join(f"{key}=?" for key in keys)
    key_values = row_key(table, normalized)
    with connect(path, write=True) as connection:
        present = connection.execute(f"SELECT 1 FROM {table} WHERE {where}", key_values).fetchone()
        if operation == "delete":
            if not present:
                return False
            connection.execute(f"DELETE FROM {table} WHERE {where}", key_values)
        elif operation == "insert":
            if present:
                raise ValueError("A record with this key already exists.")
            insert_rows(connection, table, [normalized])
        else:
            if not present:
                return False
            updated = [field for field in fields if field not in keys]
            setters = ", ".join(f"{field}=?" for field in updated)
            if table in ("stations", "trains"):
                setters += ", updated_at=CURRENT_TIMESTAMP"
            connection.execute(f"UPDATE {table} SET {setters} WHERE {where}",
                               (*[normalized[field] for field in updated], *key_values))
        errors = validate_dataset(snapshot(connection))
        if errors:
            raise ValueError(errors[0])
    return True


def set_schedule(path, actor, train_code, stops, weekdays) -> None:
    require_admin(actor)
    code = train_code.strip().upper()
    if len(stops) < 2 or not weekdays:
        raise ValueError("Supply at least two stops and one operating weekday.")
    stop_rows = [normalize_row("train_stops", {**row, "train_code": code}) for row in stops]
    day_rows = [normalize_row("service_days", {"train_code": code, "weekday": day}) for day in weekdays]
    if len({row["weekday"] for row in day_rows}) != len(day_rows):
        raise ValueError("Operating weekdays must be distinct.")
    with connect(path, write=True) as connection:
        if not connection.execute("SELECT 1 FROM trains WHERE code=?", (code,)).fetchone():
            raise LookupError("Train does not exist.")
        data = snapshot(connection)
        data["train_stops"] = [row for row in data["train_stops"] if row["train_code"] != code] + stop_rows
        data["service_days"] = [row for row in data["service_days"] if row["train_code"] != code] + day_rows
        errors = validate_dataset(data)
        if errors:
            raise ValueError(errors[0])
        connection.execute("DELETE FROM train_stops WHERE train_code=?", (code,))
        connection.execute("DELETE FROM service_days WHERE train_code=?", (code,))
        insert_rows(connection, "train_stops", stop_rows)
        insert_rows(connection, "service_days", day_rows)
