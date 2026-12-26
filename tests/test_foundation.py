import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.main import app
from app.config import Settings
from app.storage.database import initialize_database


def test_settings_reject_invalid_port():
    with patch.dict(os.environ, {"APP_PORT": "invalid"}, clear=True):
        try:
            Settings.from_environment()
        except ValueError as exc:
            assert "APP_PORT" in str(exc)
        else:
            raise AssertionError("invalid APP_PORT was accepted")


def test_sqlite_schema_is_created(tmp_path):
    settings = Settings(
        app_env="test",
        app_port=8000,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        eval_enabled=False,
    )
    initialize_database(settings)

    import sqlite3

    with sqlite3.connect(settings.sqlite_path) as connection:
        names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert {
        "shipments",
        "conversations",
        "messages",
        "actions",
        "opt_outs",
        "timeline_events",
    } <= names


def test_health_endpoint(tmp_path):
    settings = Settings(
        app_env="test",
        app_port=8000,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        eval_enabled=False,
    )
    app.state.settings = settings
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "environment": "test"}
