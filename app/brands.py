import json
import os

from app.agent import opening, say


def policy(brand):
    config = json.loads(os.getenv("BRAND_POLICIES", "{}")).get(brand, {})
    return (config.get("languages") or ["en", "hi", "hinglish", "ta"],
            config.get("actions", ["address", "reattempt", "payment-mode", "rto"]),
            config.get("tone", "neutral"))


def greeting(reason, lang, actions, tone):
    prefix = say(lang, "Hello! ", "Namaste! ", "नमस्ते! ", "வணக்கம்! ") if tone == "warm" else ""
    if reason == "COD_NOT_READY" and "payment-mode" not in actions:
        reason = "FUTURE_DELIVERY_REQUESTED"
    required = {"ADDRESS_ISSUE": {"address"}, "COD_NOT_READY": {"payment-mode", "reattempt"},
                "CUSTOMER_REFUSED": {"rto", "reattempt"}}.get(reason, {"reattempt"})
    if not required.issubset(actions):
        return prefix + say(lang, "Delivery failed. How can we help?", "Delivery nahi hui. Kaise madad karein?",
                            "डिलीवरी नहीं हुई। कैसे मदद करें?", "டெலிவரி ஆகவில்லை. எப்படி உதவலாம்?")
    return prefix + opening(reason, lang)
