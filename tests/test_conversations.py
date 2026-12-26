from datetime import date
from unittest.mock import Mock

from fastapi.testclient import TestClient
import httpx
import pytest

from app.agent import respond
from app.api.main import create_app
from app.storage.database import connect


URL = "/api/eval/conversations"
START = {"awb": "TEST123", "tms_api_key": "test-secret"}


@pytest.fixture
def chat(tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_ENABLED", "true")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "pilot.db"))
    app = create_app()
    event = {"awb": "TEST123", "customer": {"preferred_language": None},
             "reason_code": "COD_NOT_READY", "address": {"city": "Delhi"}}
    handler = Mock(return_value=httpx.Response(200, json={"data": [event], "next_page": None}))
    with TestClient(app) as client, httpx.Client(transport=httpx.MockTransport(handler)) as http:
        app.state.http = http
        result = client.post(URL, json=START).json()
        assert "Cash" in result["messages"][0]["text"]
        endpoint = f"{URL}/{result['conversation_id']}/messages"
        handler.reset_mock()
        handler.return_value = httpx.Response(200, json={"ok": True})
        yield client, handler, endpoint


def test_eval_disabled(monkeypatch):
    monkeypatch.delenv("EVAL_ENABLED", raising=False)
    assert URL not in create_app().openapi()["paths"]


def test_confirm_once(chat):
    client, handler, endpoint = chat
    response = client.post(endpoint, json={"text": "ऑनलाइन भुगतान"})
    assert "पुष्टि" in response.text
    handler.assert_not_called()
    assert "अपडेट" in client.post(endpoint, json={"text": "हाँ"}).text
    assert client.post(endpoint, json={"text": "हाँ"}).json() == {"messages": []}
    handler.assert_called_once()
    assert handler.call_args.args[0].url.path.endswith("/payment-mode")


def test_stop_is_durable_even_on_tms_error(chat):
    client, handler, endpoint = chat
    handler.return_value = httpx.Response(400)
    for text in ("STOP", "yes", "STOP"):
        assert client.post(endpoint, json={"text": text}).json() == {"messages": []}
    assert client.post(URL, json=START).json()["messages"] == []
    handler.assert_called_once()
    with connect(client.app.state.settings.database) as db:
        assert db.execute("SELECT count(*) FROM opt_outs").fetchone()[0] == 1


def test_unconfirmed_write(chat):
    client, handler, endpoint = chat
    client.post(endpoint, json={"text": "cancel"})
    handler.return_value = httpx.Response(400)
    assert client.post(endpoint, json={"text": "yes"}).status_code == 502
    assert client.post(endpoint, json={"text": "no"}).status_code == 409
    handler.assert_called_once()


def test_pin_correction_keeps_address():
    today = date(2026, 12, 21)
    lookup = Mock(side_effect=[False, True])
    draft = {}
    for text in ("12 Park Road, near Bus Stand, 110001", "Sorry, 110002", "yes"):
        _, draft, action = respond(text, "en", "ADDRESS_ISSUE", "Delhi", draft, today, lookup)
    assert action == "address"
    assert draft["body"] == {"line1": "12 Park Road", "landmark": "Bus Stand",
                             "city": "Delhi", "pincode": "110002"}


@pytest.mark.parametrize("day", ["2026-12-27", "2026-12-30", "2026-12-25"])
def test_invalid_delivery_day(day):
    _, draft, action = respond(day + " evening", "en", "", "", {}, date(2026, 12, 26), None)
    assert not draft.get("ready") and not action
