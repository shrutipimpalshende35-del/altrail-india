"""Open short-lived SQLite connections with explicit transaction boundaries."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3

DATABASE = Path(__file__).resolve().parents[1] / "data" / "altrail_india.db"
SCHEMA = Path(__file__).with_name("schema.sql")


@contextmanager
def connect(path: Path = DATABASE, *, write: bool = False, readonly: bool = False):
    target = Path(path).resolve().as_uri() + "?mode=ro" if readonly else path
    connection = sqlite3.connect(target, uri=readonly, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize(path: Path = DATABASE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA.read_text(encoding="utf-8") + "\nCOMMIT;")
