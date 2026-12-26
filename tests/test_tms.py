from unittest.mock import Mock

import httpx
import pytest

from app.storage.database import connect, initialize_database
from app.tms import TMS, RateLimit


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "pilot.db"
    initialize_database(path)
    clock = Mock()
    clock.monotonic.return_value = 0
    monkeypatch.setattr("app.tms.time", clock)
    handler = Mock()
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        yield TMS(http, "test-" + tmp_path.name, path), handler


def page(number, next_page=None):
    event = {"awb": number, "reason_code": "UNREACHABLE",
             "customer": {"preferred_language": "hi"}}
    return httpx.Response(200, json={"data": [event], "next_page": next_page})


def test_poll_replay_and_tenant_isolation(client):
    tms, handler = client
    handler.side_effect = [page("A", 2), page("B"), page("A"), page("A")]
    assert tms.poll() == 2
    assert handler.call_args.args[0].url.params["page"] == "2"
    assert tms.poll("A") == 0
    assert TMS(tms.http, "other", tms.database).poll("A") == 1
    with connect(tms.database) as db:
        assert db.execute("SELECT count(*) FROM timeline_events").fetchone()[0] == 3


def test_retry_after_and_permanent_error(client):
    from app.tms import time

    tms, handler = client
    handler.side_effect = [
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(500),
        httpx.Response(200, json={"serviceable": True}),
        httpx.Response(401),
    ]
    assert not tms.serviceable("123")
    assert tms.serviceable("560038")
    time.sleep.assert_any_call(7)
    with pytest.raises(httpx.HTTPStatusError):
        tms.shipment("A")
    assert handler.call_count == 4


def test_thirty_first_call_waits(monkeypatch):
    clock = Mock()
    clock.monotonic.side_effect = [0] * 30 + [10, 60]
    monkeypatch.setattr("app.tms.time", clock)
    limit = RateLimit()
    for _ in range(31):
        limit.acquire()
    clock.sleep.assert_called_once_with(50)


def test_lost_success_and_restart(client):
    tms, handler = client
    handler.return_value = page("A")
    tms.poll()
    bookings = set()

    def book(request):
        bookings.add(request.headers["Idempotency-Key"])
        raise httpx.ReadTimeout("response lost")

    handler.side_effect = book
    body = {"date": "2026-12-28", "slot": "morning", "note": ""}
    with pytest.raises(httpx.ReadTimeout):
        tms.write("A", "reattempt", body, "confirmation-1")
    assert len(bookings) == 1
    handler.side_effect = None
    handler.return_value = httpx.Response(200, json={"ok": True})
    restarted = TMS(tms.http, tms.headers["Authorization"].split()[1], tms.database)
    restarted.write("A", "reattempt", body, "confirmation-1")
    assert handler.call_args.args[0].headers["Idempotency-Key"] in bookings
    restarted.write("A", "reattempt", body, "confirmation-1")
    assert handler.call_count == 6
    with pytest.raises(ValueError):
        restarted.write("A", "rto", {}, "confirmation-1")
    with connect(tms.database) as db:
        assert db.execute("SELECT status FROM actions").fetchone()[0] == "sent"


@pytest.mark.parametrize("action, payload", [
    ("address", {"line1": "Test", "city": "Test", "landmark": "Park", "pincode": "560038"}),
    ("payment-mode", {"mode": "prepaid"}),
    ("rto", {"reason": "refused"}),
    ("opt-out", {}),
])
def test_write_routes(client, action, payload):
    tms, handler = client
    handler.side_effect = [page("A"), httpx.Response(200, json={"ok": True})]
    tms.poll()
    tms.write("A", action, payload, "first")
    request = handler.call_args.args[0]
    assert request.method == "POST"
    assert request.url.path == f"/v1/shipments/A/{action}"
    assert request.headers["Authorization"] == tms.headers["Authorization"]
