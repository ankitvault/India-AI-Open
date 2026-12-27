from collections import defaultdict, deque
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
import os
from threading import Lock
import time
from urllib.parse import quote

import httpx

from app.config import Settings
from app.storage.database import connect, initialize_database


BASE = "https://d2fx6o52qv8n2b.cloudfront.net/v1"
OUTCOMES = {"reattempt", "address", "payment-mode", "rto", "opt-out"}


class RateLimit:
    def __init__(self):
        self.calls = deque()
        self.lock = Lock()

    def acquire(self):
        with self.lock:
            while True:
                now = time.monotonic()
                while self.calls and now - self.calls[0] >= 60:
                    self.calls.popleft()
                if len(self.calls) < 30:
                    self.calls.append(now)
                    return
                time.sleep(60 - (now - self.calls[0]))


_limits = defaultdict(RateLimit)


def retry_delay(response, attempt):
    delay = 0.5 * 2**attempt
    value = response.headers.get("Retry-After")
    if not value:
        return delay
    try:
        return max(delay, float(value))
    except ValueError:
        try:
            deadline = parsedate_to_datetime(value)
            return max(delay, (deadline - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return delay


class TMS:
    def __init__(self, http, api_key, database):
        if not api_key.strip():
            raise ValueError("Missing TMS API key")
        self.http = http
        self.database = database
        self.headers = {"Authorization": f"Bearer {api_key}"}
        self.tenant = sha256(api_key.encode()).hexdigest()
        self.limit = _limits[self.tenant]

    def _request(self, path, *, params=None, payload=None, key=None):
        headers = self.headers.copy()
        if key:
            headers["Idempotency-Key"] = key
        for attempt in range(4):
            self.limit.acquire()
            if key:
                with connect(self.database) as db:
                    db.execute("""INSERT INTO timeline_events
                        SELECT lower(hex(randomblob(16))), shipment_id, 'tms.attempt',
                               'system', NULL, CURRENT_TIMESTAMP FROM actions WHERE id=?""", (key,))
            try:
                response = self.http.request(
                    "POST" if key else "GET", BASE + path,
                    headers=headers, params=params, json=payload,
                )
            except httpx.TransportError:
                if attempt == 3:
                    raise
                time.sleep(0.5 * 2**attempt)
                continue
            if attempt < 3 and (response.status_code == 429 or response.is_server_error):
                time.sleep(retry_delay(response, attempt))
                continue
            response.raise_for_status()
            return response.json() if response.content else {}

    def shipment(self, awb):
        return self._request("/shipments/" + quote(awb, safe=""))

    def serviceable(self, pin):
        if len(pin) != 6 or not pin.isascii() or not pin.isdigit():
            return False
        return self._request("/pincodes/" + pin).get("serviceable") is True

    def open_events(self, awb=None):
        params = {"status": "open", "page": 1, "per_page": 50}
        if awb:
            params["awb"] = awb
        seen = set()
        while params["page"] is not None:
            if params["page"] in seen:
                raise ValueError("Repeated NDR page")
            seen.add(params["page"])
            batch = self._request("/ndr", params=params)
            yield from batch["data"]
            params["page"] = batch["next_page"]

    def shipment_id(self, awb):
        return f"{self.tenant}:{awb}"

    def poll(self, awb=None):
        added = 0
        for event in self.open_events(awb):
            added += self.import_event(event)
        return added

    def import_event(self, event):
        number = event["awb"]
        sid = self.shipment_id(number)
        language = event["customer"].get("preferred_language")
        with connect(self.database) as db:
            result = db.execute("""
                INSERT INTO shipments
                    (id, awb, reason, customer_language, created_at, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO NOTHING
            """, (sid, number, event["reason_code"], language))
            if result.rowcount:
                db.execute("INSERT INTO shipment_metadata VALUES (?, ?, ?)",
                           (sid, event.get("brand") or "", event.get("attempted_at")))
                db.execute("""
                    INSERT INTO timeline_events (id, shipment_id, event_type, actor, created_at)
                    VALUES (?, ?, 'ndr.opened', 'tms', CURRENT_TIMESTAMP)
                """, (sid, sid))
            return result.rowcount

    def write(self, awb, outcome, payload, decision_id):
        """Reuse the confirmed decision ID across retries, including after restart."""
        if outcome not in OUTCOMES or not decision_id:
            raise ValueError("Expected a supported outcome and decision ID")
        sid = self.shipment_id(awb)
        key = sha256(json.dumps([sid, decision_id]).encode()).hexdigest()
        body = json.dumps(payload, sort_keys=True)
        with connect(self.database) as db:
            db.execute("""
                INSERT INTO actions
                    (id, shipment_id, action_type, status, idempotency_key, payload_json, created_at)
                VALUES (?, ?, ?, 'pending', ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO NOTHING
            """, (key, sid, outcome, key, body))
            row = db.execute("SELECT * FROM actions WHERE id = ?", (key,)).fetchone()
            if row["action_type"] != outcome or row["payload_json"] != body:
                raise ValueError("Decision already recorded with different details")
            if row["status"] == "sent":
                return

        self._request(f"/shipments/{quote(awb, safe='')}/{outcome}", payload=payload, key=key)
        with connect(self.database) as db:
            changed = db.execute(
                "UPDATE actions SET status = 'sent' WHERE id = ? AND status = 'pending'", (key,)
            )
            if changed.rowcount:
                db.execute("""
                    INSERT INTO timeline_events (id, shipment_id, event_type, actor, created_at)
                    VALUES (?, ?, ?, 'agent', CURRENT_TIMESTAMP)
                """, (key, sid, outcome))


if __name__ == "__main__":
    path = Settings.from_environment().database
    initialize_database(path)
    with httpx.Client(timeout=10) as client:
        tms = TMS(client, os.environ["TMS_API_KEY"], path)
        print(f"Imported {tms.poll()} new shipments")
