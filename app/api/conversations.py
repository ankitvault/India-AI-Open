from datetime import datetime, timedelta, timezone
import json
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
import httpx
from pydantic import BaseModel, Field, SecretStr

from app.agent import is_stop, language, opening, respond, say
from app.brands import policy, greeting
from app.storage.database import connect
from app.tms import TMS


router = APIRouter(prefix="/api/eval/conversations")
IST = timezone(timedelta(hours=5, minutes=30))
locks = [Lock() for _ in range(64)]


class Start(BaseModel):
    awb: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    tms_api_key: SecretStr


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def record(db, cid, sid, direction, text, actor=None):
    mid = uuid4().hex
    db.execute("INSERT INTO messages VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
               (mid, cid, direction, text))
    actor = actor or ("customer" if direction == "inbound" else "agent")
    db.execute("INSERT INTO timeline_events VALUES (?, ?, 'message', ?, ?, CURRENT_TIMESTAMP)",
               (mid, sid, actor, mid))


def replies(text):
    return [{"text": text}] if text else []


@router.post("")
def start(body: Start, request: Request):
    state = request.app.state
    key = body.tms_api_key.get_secret_value()
    if not key or not key.isascii() or not key.isprintable() or key != key.strip():
        raise HTTPException(400, "Invalid key")
    tms = TMS(state.http, key, state.settings.database)
    return begin(state, tms, body.awb)


def begin(state, tms, awb, event=None):
    path = state.settings.database
    sid = tms.shipment_id(awb)
    with locks[hash(sid) % len(locks)]:
        with connect(path) as db:
            row = db.execute("""SELECT c.id, c.opted_out, m.text FROM conversations c
                LEFT JOIN messages m ON m.conversation_id=c.id AND m.direction='outbound'
                WHERE c.shipment_id=? ORDER BY m.rowid DESC LIMIT 1""", (sid,)).fetchone()
        if row:
            state.sessions[row["id"]] = tms
            return {"conversation_id": row["id"], "messages": replies(None if row["opted_out"] else row["text"])}
        try:
            event = event or next((e for e in tms.open_events(awb) if e["awb"] == awb), None)
        except httpx.HTTPError:
            raise HTTPException(502, "Shipment lookup failed") from None
        if not event:
            raise HTTPException(404, "Open NDR not found")
        tms.import_event(event)
        cid = uuid4().hex
        lang = event["customer"].get("preferred_language") or "en"
        languages, actions, tone = policy(event.get("brand"))
        if lang not in languages:
            lang = languages[0]
        text = greeting(event["reason_code"], lang, actions, tone)
        with connect(path) as db:
            db.execute("""INSERT INTO conversations (id, shipment_id, created_at, updated_at)
                          VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""", (cid, sid))
            db.execute("INSERT INTO chat_context VALUES (?, ?, ?, '{}')",
                       (cid, lang, event["address"]["city"]))
            record(db, cid, sid, "outbound", text)
        state.sessions[cid] = tms
        return {"conversation_id": cid, "messages": replies(text)}


@router.post("/{cid}/messages")
def message(cid: str, body: Message, request: Request):
    return deliver(request.app.state, cid, body)


def deliver(state, cid, body):
    tms = state.sessions.get(cid)
    if not tms:
        raise HTTPException(404, "Start the conversation again")
    path = state.settings.database
    with connect(path) as db:
        sid = db.execute("SELECT shipment_id FROM conversations WHERE id=?", (cid,)).fetchone()[0]
    with locks[hash(sid) % len(locks)]:
        with connect(path) as db:
            row = db.execute("""SELECT c.*, x.lang, x.city, x.draft, s.reason, s.awb, b.brand
                FROM conversations c JOIN chat_context x ON x.id=c.id
                JOIN shipments s ON s.id=c.shipment_id LEFT JOIN shipment_metadata b ON b.id=s.id
                WHERE c.id=?""", (cid,)).fetchone()
            if row["opted_out"]:
                return {"messages": []}
            record(db, cid, sid, "inbound", body.text)
            if row["human_takeover"] or row["state"] == "closed":
                if not is_stop(body.text):
                    return {"messages": []}
        languages, allowed, tone = policy(row["brand"])
        lang = language(body.text, row["lang"])
        if lang not in languages:
            lang = languages[0]
        draft = json.loads(row["draft"])
        try:
            reply, draft, action = respond(body.text, lang, row["reason"], row["city"], draft,
                                               datetime.now(IST).date(), tms.serviceable)
        except httpx.HTTPError:
            raise HTTPException(502, "PIN lookup failed") from None
        if row["state"] == "pending" and action not in {"opt-out", json.loads(row["draft"])["action"]}:
            raise HTTPException(409, "Previous write unconfirmed. Retry the confirmation.")
        if action != "opt-out" and (row["state"] == "closed" or row["human_takeover"]):
            return {"messages": []}
        if reply == opening(row["reason"], lang):
            reply = greeting(row["reason"], lang, allowed, tone)
        requested = action or draft.get("action")
        if requested and requested not in {"close", "opt-out"} and requested not in allowed:
            reply = say(lang, "An operator will review this request.", "Operator is request ko dekhenge.",
                        "ऑपरेटर अनुरोध देखेंगे।", "உங்கள் கோரிக்கையை ஊழியர் பரிசீலிப்பார்.")
            with connect(path) as db:
                db.execute("UPDATE conversations SET state='review', human_takeover=1 WHERE id=?", (cid,))
                db.execute("UPDATE chat_context SET draft='{}' WHERE id=?", (cid,))
                db.execute("INSERT INTO timeline_events VALUES (?, ?, 'brand.review', 'system', NULL, CURRENT_TIMESTAMP)",
                           (uuid4().hex, sid))
                record(db, cid, sid, "outbound", reply)
            return {"messages": replies(reply)}
        status = "active"
        if action == "close":
            status = "closed"
        elif action:
            stop = action == "opt-out"
            with connect(path) as db:
                if stop:
                    db.execute("INSERT OR IGNORE INTO opt_outs VALUES (?, CURRENT_TIMESTAMP, 'chat')", (sid,))
                db.execute("UPDATE conversations SET state='pending', opted_out=? WHERE id=?", (stop, cid))
            try:
                tms.write(row["awb"], action, draft.get("body", {}), cid + ":" + action)
            except httpx.HTTPError:
                with connect(path) as db:
                    db.execute("""INSERT INTO timeline_events VALUES
                        (?, ?, 'tms.unconfirmed', 'system', NULL, CURRENT_TIMESTAMP)""", (uuid4().hex, sid))
                if stop:
                    return {"messages": []}
                raise HTTPException(502, "Write unconfirmed. Retry this confirmation.") from None
            status = "closed"
            if not stop:
                reply = say(lang, "Confirmed. Your delivery record has been updated.",
                            "Confirm ho gaya. Delivery record update ho gaya hai.",
                            "पुष्टि हो गई। डिलीवरी रिकॉर्ड अपडेट हो गया है।",
                            "உறுதி செய்யப்பட்டது. டெலிவரி பதிவு புதுப்பிக்கப்பட்டது.")
            draft = {}
        with connect(path) as db:
            db.execute("UPDATE chat_context SET lang=?, draft=? WHERE id=?", (lang, json.dumps(draft), cid))
            db.execute("UPDATE conversations SET state=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, cid))
            if reply:
                record(db, cid, sid, "outbound", reply)
        return {"messages": replies(reply)}
