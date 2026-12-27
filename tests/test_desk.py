from fastapi.testclient import TestClient
import pytest

from app.api.desk import remind
from app.api.main import create_app
from app.storage.database import connect

DEMO = {"Authorization": "Demo " + "a" * 32}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "desk.db"))
    monkeypatch.delenv("TMS_API_KEY", raising=False)
    monkeypatch.delenv("OPS_TOKEN", raising=False)
    with TestClient(create_app()) as client:
        yield client


def test_access_and_origin(desk):
    assert desk.get("/api/cases").status_code == 401
    origin = "https://india-ai-open-rho.vercel.app"
    res = desk.options("/api/cases", headers={"Origin": origin,
        "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
    assert res.headers["access-control-allow-origin"] == origin
    cases = desk.get("/api/cases", headers=DEMO).json()["cases"]
    assert len(cases) == 6
    other = {"Authorization": "Demo " + "b" * 32}
    assert desk.get("/api/cases/" + cases[0]["id"], headers=other).status_code == 404


def test_takeover_and_stop(desk):
    cid = desk.get("/api/cases", headers=DEMO).json()["cases"][0]["id"]
    path = "/api/cases/" + cid
    customer = {"Authorization": "Chat " + cid}
    assert desk.post(path + "/takeover", headers=DEMO, json={"enabled": True}).is_success
    assert not desk.post("/api/chat", headers=customer, json={"text": "pay online"}).json()["messages"]
    assert desk.post(path + "/reply", headers=DEMO, json={"text": "Hello"}).is_success
    desk.post("/api/chat", headers=customer, json={"text": "STOP"})
    assert desk.post(path + "/reply", headers=DEMO, json={"text": "Hi"}).status_code == 409
    assert desk.get("/api/chat", headers=customer).json()["closed"]


def test_once_then_review(desk):
    desk.get("/api/cases", headers=DEMO)
    path = desk.app.state.settings.database
    with connect(path) as db:
        db.execute("UPDATE conversations SET created_at='2020-01-01'")
    remind(path)
    with connect(path) as db:
        db.execute("UPDATE reminders SET sent_at='2020-01-01'")
    remind(path)
    remind(path)
    with connect(path) as db:
        assert db.execute("SELECT count(*) FROM messages").fetchone()[0] == 12
        assert db.execute("SELECT sum(human_takeover) FROM conversations").fetchone()[0] == 6


def test_demo_resolution(desk):
    cid = desk.get("/api/cases", headers=DEMO).json()["cases"][0]["id"]
    for text in ["pay online", "yes", "yes"]:
        assert desk.post("/api/chat", headers={"Authorization": "Chat " + cid},
                         json={"text": text}).is_success
    metrics = desk.get("/api/cases", headers=DEMO).json()["metrics"]
    assert metrics["contacted"] == metrics["resolved"] == 1
    assert metrics["rescued"] == 16.7
    assert metrics["cost_per_rescue"] == 2.0


def test_render_dashboard(desk):
    assert "Shipment queue" in desk.get("/desk").text
    for asset in ("/config.js", "/style.css", "/app.js?v=2"):
        assert desk.get(asset).is_success


def test_brand_handoff(desk, monkeypatch):
    monkeypatch.setenv("BRAND_POLICIES", '{"Wakefit":{"tone":"warm","languages":["en"],"actions":["reattempt"]}}')
    cid = desk.get("/api/cases", headers=DEMO).json()["cases"][2]["id"]
    headers = {"Authorization": "Chat " + cid}
    assert desk.get("/api/chat", headers=headers).json()["messages"][0]["text"].startswith("Hello!")
    result = desk.post("/api/chat", headers=headers, json={"text": "pay online"})
    assert "operator" in result.json()["messages"][0]["text"]
    assert desk.get("/api/chat", headers=headers).json()["human"]


def test_resume_discards_old_confirmation(desk):
    cid = desk.get("/api/cases", headers=DEMO).json()["cases"][0]["id"]
    headers = {"Authorization": "Chat " + cid}
    desk.post("/api/chat", headers=headers, json={"text": "cancel"})
    for enabled in (True, False):
        desk.post(f"/api/cases/{cid}/takeover", headers=DEMO, json={"enabled": enabled})
    desk.post("/api/chat", headers=headers, json={"text": "yes"})
    assert not desk.get("/api/chat", headers=headers).json()["closed"]
