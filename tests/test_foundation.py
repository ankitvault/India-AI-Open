import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.storage.database import connect


def test_restart_preserves_shipments(tmp_path, monkeypatch):
    path = tmp_path / "data" / "test.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/").json() == {"status": "ok"}
        assert client.head("/").status_code == 200
        with connect(path) as db:
            db.execute("""INSERT INTO shipments (id, awb, created_at, updated_at)
                          VALUES ('1', 'A1', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""")
    with TestClient(app), connect(path) as db:
        assert db.execute("SELECT awb FROM shipments").fetchone()[0] == "A1"


@pytest.mark.parametrize("name", ["DATABASE_PATH", "EVAL_ENABLED"])
def test_invalid_settings_stop_startup(name, monkeypatch):
    monkeypatch.setenv(name, "")
    with pytest.raises(ValueError, match=name), TestClient(app):
        pass
