import sqlite3
from pathlib import Path

from app.config import Settings


SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def database_path(settings: Settings) -> Path:
    path = settings.sqlite_path
    if path == Path(":memory:"):
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def connect(settings: Settings) -> sqlite3.Connection:
    path = database_path(settings)
    connection = sqlite3.connect(str(path), check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(settings: Settings) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with connect(settings) as connection:
        connection.executescript(schema)
        result = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'shipments'"
        ).fetchone()
    if result is None:
        raise RuntimeError("Database initialization failed: shipments table missing")
