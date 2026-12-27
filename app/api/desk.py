import asyncio
from hmac import compare_digest
import os
import re
from statistics import median
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
import httpx
from pydantic import BaseModel

from app.agent import say
from app.api.conversations import Message, begin, deliver, locks, record
from app.storage.database import connect
from app.tms import TMS


router = APIRouter(prefix="/api")
EXAMPLES = [
    ("CUSTOMER_NOT_REACHABLE", "en", "Bengaluru"),
    ("ADDRESS_ISSUE", "en", "Delhi"),
    ("COD_NOT_READY", "hi", "Jaipur"),
    ("CUSTOMER_REFUSED", "ta", "Chennai"),
    ("FUTURE_DELIVERY_REQUESTED", "hinglish", "Mumbai"),
    ("COD_NOT_READY", "en", "Pune"),
]


class Demo(TMS):
    """Keep the same write ledger but never contact the transport service."""
    def _request(self, path, **kwargs):
        if path.startswith("/pincodes/"):
            return {"serviceable": path.split("/")[-1] not in {"111111", "999999"}}
        return {"ok": True}


def workspace(request: Request, authorization: str = Header("")):
    state = request.app.state
    if re.fullmatch(r"Demo [a-f0-9]{32}", authorization):
        return Demo(None, authorization, state.settings.database)
    secret = os.getenv("OPS_TOKEN", "")
    if not secret or not compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401, "Check the operator token")
    if not state.live:
        raise HTTPException(503, "Set TMS_API_KEY on Render first")
    return state.live


def audit(db, sid, event, actor="operator"):
    db.execute("INSERT INTO timeline_events VALUES (?, ?, ?, ?, NULL, CURRENT_TIMESTAMP)",
               (uuid4().hex, sid, event, actor))


def owned(db, cid, tms):
    case = db.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
    if not case or not case["shipment_id"].startswith(tms.tenant + ":"):
        raise HTTPException(404, "Case not found")
    return case


def seed(state, tms):
    for index, (reason, lang, city) in enumerate(EXAMPLES):
        awb = f"DLV{820145 + index * 13}"
        begin(state, tms, awb, {"awb": awb, "reason_code": reason, "brand": "Wakefit",
              "customer": {"preferred_language": lang}, "address": {"city": city}})


@router.get("/cases")
def cases(request: Request, tms=Depends(workspace)):
    state = request.app.state
    with connect(tms.database) as db:
        rows = db.execute("""
            SELECT c.id, s.awb, s.reason, x.lang, x.city, c.state, c.human_takeover,
                   c.opted_out, c.created_at, c.updated_at,
                   EXISTS(SELECT 1 FROM messages WHERE conversation_id=c.id
                          AND direction='inbound') contacted,
                   (SELECT action_type FROM actions WHERE shipment_id=s.id
                    AND status='sent' AND action_type!='opt-out' LIMIT 1) outcome,
                   b.brand, (SELECT count(*) FROM messages WHERE conversation_id=c.id
                              AND direction='outbound') outbound,
                   max(0, unixepoch(c.updated_at)-coalesce(unixepoch(b.attempted_at),unixepoch(s.created_at))) elapsed
            FROM shipments s JOIN conversations c ON c.shipment_id=s.id
            JOIN chat_context x ON x.id=c.id LEFT JOIN shipment_metadata b ON b.id=s.id WHERE s.id GLOB ?
            ORDER BY c.rowid""", (tms.tenant + ":*",)).fetchall()
    if isinstance(tms, Demo) and len(rows) < len(EXAMPLES):
        seed(state, tms)
        return cases(request, tms)
    for row in rows:
        state.sessions[row["id"]] = tms
    resolved = [r for r in rows if r["outcome"]]
    saved = sum(r["outcome"] != "rto" for r in resolved)
    rate = float(os.getenv("OUTBOUND_INR", "0.25"))
    overhead = float(os.getenv("PILOT_OVERHEAD_INR", "0"))
    cost = overhead + rate * sum(r["outbound"] for r in rows)
    metrics = {
        "cost_per_rescue": round(cost / saved, 2) if saved else None,
        "outbound_rate": rate, "overhead": overhead,
        "contacted": sum(r["contacted"] for r in rows),
        "resolved": len(resolved),
        "rescued": round(100 * saved / len(rows), 1) if rows else 0,
        "seconds": median(r["elapsed"] for r in resolved) if resolved else None,
    }
    return {"cases": [dict(r) for r in rows], "metrics": metrics,
            "sync": "Simulated" if isinstance(tms, Demo) else state.sync}


@router.get("/cases/{cid}")
def history(cid: str, tms=Depends(workspace)):
    with connect(tms.database) as db:
        case = owned(db, cid, tms)
        events = db.execute("""
            SELECT e.actor, e.event_type, e.created_at, m.text FROM timeline_events e
            LEFT JOIN messages m ON e.details=m.id
            WHERE e.shipment_id=? ORDER BY e.rowid""", (case["shipment_id"],))
        return [dict(row) for row in events]


class Takeover(BaseModel):
    enabled: bool


@router.post("/cases/{cid}/takeover")
def takeover(cid: str, body: Takeover, tms=Depends(workspace)):
    with connect(tms.database) as db:
        sid = owned(db, cid, tms)["shipment_id"]
        with locks[hash(sid) % len(locks)]:
            case = owned(db, cid, tms)
            if case["opted_out"] or case["state"] in {"closed", "pending"}:
                raise HTTPException(409, "Case unavailable")
            db.execute("UPDATE conversations SET human_takeover=? WHERE id=?", (body.enabled, cid))
            db.execute("UPDATE chat_context SET draft='{}' WHERE id=?", (cid,))
            audit(db, sid, "Operator joined" if body.enabled else "Agent resumed")


@router.post("/cases/{cid}/reply")
def reply(cid: str, body: Message, tms=Depends(workspace)):
    if re.search("refund|discount|free delivery|छूट|रिफंड|தள்ளுபடி", body.text, re.I):
        raise HTTPException(400, "Commercial promises are outside the pilot")
    with connect(tms.database) as db:
        sid = owned(db, cid, tms)["shipment_id"]
        with locks[hash(sid) % len(locks)]:
            case = owned(db, cid, tms)
            if not case["human_takeover"] or case["opted_out"] or case["state"] == "closed":
                raise HTTPException(409, "Take over an open case first")
            record(db, cid, sid, "outbound", body.text, "operator")


def customer_case(request, token):
    state = request.app.state
    cid = token.removeprefix("Chat ")
    if not re.fullmatch("[0-9a-f]{32}", cid):
        raise HTTPException(404, "Invalid chat link")
    with connect(state.settings.database) as db:
        case = db.execute("""SELECT c.state, c.opted_out, c.human_takeover, s.awb, s.id sid
            FROM conversations c JOIN shipments s ON c.shipment_id=s.id WHERE c.id=?""", (cid,)).fetchone()
    if not case:
        raise HTTPException(404, "Chat unavailable")
    if state.live and case["sid"].startswith(state.live.tenant + ":"):
        state.sessions[cid] = state.live
    return cid, case


@router.get("/chat")
def chat(request: Request, authorization: str = Header("")):
    cid, case = customer_case(request, authorization)
    with connect(request.app.state.settings.database) as db:
        messages = db.execute("""SELECT text, direction, created_at FROM messages
                               WHERE conversation_id=? ORDER BY rowid""", (cid,))
        return {"awb": case["awb"], "closed": bool(case["opted_out"] or case["state"] == "closed"),
                "human": bool(case["human_takeover"]), "messages": [dict(m) for m in messages]}


@router.post("/chat")
def send(request: Request, body: Message, authorization: str = Header("")):
    cid, _ = customer_case(request, authorization)
    return deliver(request.app.state, cid, body)


def remind(path):
    delay = max(1, int(os.getenv("REMINDER_SECONDS", "1800")))
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("""SELECT c.*, x.lang, r.sent_at FROM conversations c
            JOIN chat_context x ON x.id=c.id LEFT JOIN reminders r ON r.conversation_id=c.id
            WHERE c.state='started' AND NOT c.opted_out AND NOT c.human_takeover
            AND unixepoch()-unixepoch(coalesce(r.sent_at,c.created_at))>=?
            AND NOT EXISTS(SELECT 1 FROM messages WHERE conversation_id=c.id AND direction='inbound')""",
                          (delay,)).fetchall()
        for row in rows:
            cid, sid = row["id"], row["shipment_id"]
            if row["sent_at"]:
                db.execute("UPDATE conversations SET human_takeover=1, state='review' WHERE id=?", (cid,))
                audit(db, sid, "No reply · desk review", "system")
            else:
                db.execute("INSERT INTO reminders(conversation_id) VALUES (?)", (cid,))
                text = say(row["lang"], "Still need your parcel? Reply here for help.",
                           "Parcel chahiye? Yahin reply karein.", "पार्सल चाहिए? यहाँ जवाब दें।",
                           "பார்சல் வேண்டுமா? இங்கே பதிலளிக்கவும்.")
                record(db, cid, sid, "outbound", text)
                audit(db, sid, "Reminder sent", "system")


def retry_opt_outs(state):
    with connect(state.settings.database) as db:
        pending = db.execute("""SELECT c.id, s.awb, s.id sid FROM conversations c
            JOIN shipments s ON s.id=c.shipment_id
            WHERE c.opted_out=1 AND c.state='pending'""").fetchall()
    for row in pending:
        tms = state.sessions.get(row["id"])
        if state.live and row["sid"].startswith(state.live.tenant + ":"):
            tms = state.live
        if tms is None:
            continue
        try:
            tms.write(row["awb"], "opt-out", {}, row["id"] + ":opt-out")
        except httpx.HTTPError:
            continue
        with connect(state.settings.database) as db:
            db.execute("UPDATE conversations SET state='closed' WHERE id=?", (row["id"],))


def poll(state):
    state.sync = "Syncing"
    try:
        for event in state.live.open_events():
            if state.stopping:
                return
            begin(state, state.live, event["awb"], event)
        state.sync = "Synced"
    except (httpx.HTTPError, ValueError, KeyError):
        state.sync = "TMS unavailable · retry scheduled"


async def schedule(state, task, argument, interval):
    while not state.stopping:
        await asyncio.to_thread(task, argument)
        await asyncio.sleep(interval)
