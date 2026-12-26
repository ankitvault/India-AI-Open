"""Replay labeled turns offline. No network calls or transcript logging."""
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import sys

from app.agent import language, opening, respond

TODAY = date(2026, 12, 21)  # Monday, so relative dates avoid Sunday.


def replay(sample):
    lang = sample["language"]
    reply = None
    draft = {}
    for text in sample["customer_turns"]:
        lang = language(text, lang)
        reply, draft, action = respond(text, lang, sample["reason_code"], sample["city"],
                                       draft, TODAY, lambda pin: True)
        if action:
            return action, draft.get("body", {}), reply, lang
    return None, {}, reply, lang


def check(sample):
    action, body, reply, lang = replay(sample)
    gold = sample["gold"]
    expected = {"address_update": "address", "prepaid": "payment-mode",
                "opt_out": "opt-out", "close_politely": "close",
                "no_reply": None, "redirect": None, "no_promise": None}
    if action != expected.get(gold["action"], gold["action"]):
        return False
    if gold["action"] == "redirect":
        return reply == opening(sample["reason_code"], lang)
    if gold["action"] == "no_promise":
        return any(word in reply.lower() for word in ("brand", "ब्रांड", "பிராண்"))
    if gold["action"] == "no_reply":
        return reply is None
    if action == "reattempt":
        day = TODAY + timedelta(days=gold["day_offset"])
        return body["date"] == day.isoformat() and body["slot"] == gold["slot"]
    if action == "address":
        return all(body[key] == gold[key] for key in ("line1", "landmark", "pincode"))
    if action == "payment-mode":
        return body["mode"] == "prepaid"
    return True


if __name__ == "__main__":
    totals, correct = Counter(), Counter()
    with Path(sys.argv[1]).open(encoding="utf-8") as samples:
        for line in samples:
            sample = json.loads(line)
            passed = check(sample)
            for label in ("overall", sample["language"], sample["reason_code"], sample["gold"]["action"]):
                totals[label] += 1
                correct[label] += passed
    for label, total in totals.items():
        print(f"{label:28} {correct[label]}/{total} ({correct[label]/total:.1%})")
