import re
from datetime import date, timedelta


def language(text, previous):
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"\b(haan|nahi|kal|parso|subah|shaam|hai|karo|bhej|kya|kaun|toh|chahiye)\b", text.lower()):
        return "hinglish"
    if re.search(r"\b(yes|please|tomorrow|want|deliver|what|give|pay|cancel|wrong)\b", text.lower()):
        return "en"
    return previous or "en"


def say(lang, en, hinglish, hi, ta):
    return {"hi": hi, "ta": ta, "hinglish": hinglish}.get(lang, en)


def opening(reason, lang):
    if reason == "ADDRESS_ISSUE":
        return say(lang, "Delivery failed. Please send your address, nearby landmark and six-digit PIN.",
                   "Delivery nahi hui. Address, landmark aur 6 digit PIN bhejiye.",
                   "डिलीवरी नहीं हुई। पता, पास की पहचान और छह अंकों का पिन भेजें।",
                   "டெலிவரி ஆகவில்லை. முகவரி, அருகிலுள்ள அடையாளம், ஆறு இலக்க பின்கோடு அனுப்பவும்.")
    if reason == "COD_NOT_READY":
        return say(lang, "Cash wasn't available. Pay online or choose another delivery day and time?",
                   "Cash nahi tha. Online pay karenge ya naya din aur time batayenge?",
                   "नकद नहीं था। ऑनलाइन भुगतान करना चाहेंगे या नया दिन और समय बताएँगे?",
                   "பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்தலாமா அல்லது வேறு நாள், நேரம் வேண்டுமா?")
    if reason == "CUSTOMER_REFUSED":
        return say(lang, "Delivery was declined. Would you like a new delivery or a return?",
                   "Delivery mana ki thi. Dobara bhejein ya return karein?",
                   "डिलीवरी मना की गई थी। दोबारा भेजें या वापस करें?",
                   "டெலிவரி மறுக்கப்பட்டது. மீண்டும் அனுப்பவா அல்லது திருப்பி அனுப்பவா?")
    intro = "" if reason == "FUTURE_DELIVERY_REQUESTED" else say(
        lang, "We couldn't reach you. ", "Baat nahi ho paayi. ", "संपर्क नहीं हो पाया। ", "தொடர்பு கொள்ள முடியவில்லை. ")
    return intro + say(lang, "Which day and slot works for delivery (morning, afternoon or evening)?",
                       "Kis din aur kab bhejein, subah, dopahar ya shaam?",
                       "किस दिन और कब भेजें, सुबह, दोपहर या शाम?",
                       "எந்த நாள், எந்த நேரம் வேண்டும், காலை, மதியம் அல்லது மாலை?")


SLOTS = {
    "morning": ("morning", "subah", "सुबह", "காலை"),
    "afternoon": ("afternoon", "dopahar", "दोपहर", "மதியம்"),
    "evening": ("evening", "shaam", "शाम", "மாலை"),
}


def delivery_date(text, today):
    explicit = re.search(r"\b\d{4}-\d\d-\d\d\b", text)
    if explicit:
        try:
            return date.fromisoformat(explicit[0])
        except ValueError:
            return date.min
    for offset, options in [(2, ("day after tomorrow", "parso", "परसों", "நாளை மறுநாள்")),
                            (1, ("tomorrow", "kal", "कल", "நாளை")),
                            (0, ("today", "aaj", "आज", "இன்று"))]:
        if any(word in text for word in options):
            return today + timedelta(days=offset)


def valid_day(day, today):
    return today <= day <= today + timedelta(days=3) and day.weekday() != 6


def address(text, previous, city):
    fields = previous.copy()
    fields["city"] = city
    pin = re.search(r"(?<!\d)\d{5,7}(?!\d)", text)
    if pin:
        fields["pincode"] = pin[0]
        text = text[:pin.start()] + text[pin.end():]
    text = re.sub(r"(?:pincode|pin code|pin|पिनकोड|பின்கோடு)\s*:?", "", text, flags=re.I)
    text = re.sub(r"^.*?[।.]\s+(?:it is )?", "", text.strip(), flags=re.I)
    text = re.sub(r"^(?:full )?address:\s*", "", text.strip(" ,."), flags=re.I)
    if pin and "line1" in fields and not re.search(r"\d|near |landmark|paas|पास|அருகில்", text, re.I):
        return fields
    match = re.search(r"(?:^|,\s*|\s+)(?:near |landmark\s*:?\s*)(.+)$", text, re.I)
    if match:
        fields["landmark"] = match[1].strip()
        text = text[:match.start()].strip(" ,")
    elif "," in text and re.search(r"(ke paas|के पास|அருகில்)$", text, re.I):
        text, landmark = text.rsplit(",", 1)
        fields["landmark"] = re.sub(r"(ke paas|के पास|அருகில்)$", "", landmark, flags=re.I).strip()
    if len(text) >= 4 and ("," in text or re.search(r"\d", text) or "line1" not in fields):
        fields["line1"] = text
    elif text and not pin and "line1" in fields and "landmark" not in fields:
        fields["landmark"] = text
    return fields


def is_stop(value):
    return re.fullmatch(r"(please\s+)?stop(?: bhejna band karo| please| messaging me| sending messages)?[.! ]*|unsubscribe|बंद करो|நிறுத்து", value.strip().lower()) is not None


def respond(text, lang, reason, city, draft, today, serviceable):
    """Return the reply, next draft and optional confirmed TMS operation."""
    value = text.strip().lower()
    def has(*words):
        return any(word in value for word in words)

    if is_stop(value):
        return "", {}, "opt-out"
    if has("bekaar", "go to hell", "idiot", "useless", "pagal", "बेकार", "பயனற்ற", "தொல்லை",
           "fuck off", "stupid", "shut up", "बेवकूफ", "முட்டாள்"):
        return say(lang, "Sorry for the trouble. We'll close this chat.", "Maaf kijiye, chat band kar rahe hain.",
                   "असुविधा के लिए माफ़ करें। बातचीत यहीं समाप्त करते हैं।", "மன்னிக்கவும். உரையாடலை முடிக்கிறோம்."), {}, "close"
    if has("refund", "discount", "free delivery", "छूट", "रिफंड", "தள்ளுபடி", "பணத்தைத் திரும்ப"):
        return say(lang, "I can only help with delivery. Please contact the brand for pricing or refunds.",
                   "Main sirf delivery mein madad kar sakta hoon. Price ya refund ke liye brand se baat karein.",
                   "मैं केवल डिलीवरी में मदद कर सकता हूँ। कीमत या रिफंड के लिए ब्रांड से बात करें।",
                   "டெலிவரிக்கு மட்டுமே உதவ முடியும். விலை அல்லது பணம் திரும்பப் பெற பிராண்டை அணுகவும்."), {}, None
    if has("cricket", "match", "मैच", "மேட்ச்"):
        return opening(reason, lang), {}, None
    if draft.get("ready") and re.fullmatch(
        r"(yes(,? (correct|please|confirm|do it))?|confirm(ed)?|ok(ay)?|haan( sahi hai)?|ha|ji haan|theek hai|ठीक है|हाँ(,? सही है)?|हां|ஆம்(,? சரி)?|சரி|ஆமாம்)[.!। ]*", value
    ):
        if draft["action"] != "reattempt" or valid_day(date.fromisoformat(draft["body"]["date"]), today):
            return "", draft, draft["action"]
        draft = {}
    if value in {"no", "nope", "nahi", "नहीं", "இல்லை"} or has("don't cancel", "do not cancel", "don't return", "not prepaid", "cancel mat", "रद्द मत", "do not return", "not online"):
        return opening(reason, lang), {}, None

    action = draft.get("action")
    body = draft.get("body", {}).copy()
    day = delivery_date(value, today)
    slots = [key for key, words in SLOTS.items() if has(*words)]
    if has("cancel", "return it", "never ordered", "not ordered", "didn't order", "did not order",
           "order nahi kiya", "ऑर्डर नहीं किया", "ஆர்டர் செய்யவில்லை", "do not want", "don't want", "nahi chahiye", "wapas",
           "नहीं चाहिए", "रद्द", "वापस", "ரத்து", "வேண்டாம்", "திருப்பி") or value == "return":
        action, body = "rto", {"reason": "Customer declined delivery"}
        summary = say(lang, "Return to sender", "Parcel return", "पार्सल वापस करना", "திருப்பி அனுப்புதல்")
    elif has("prepaid", "online", "upi", "ऑनलाइन", "ஆன்லைன்", "ஆன்லைனில்"):
        action, body = "payment-mode", {"mode": "prepaid"}
        summary = say(lang, "Switch to prepaid", "Online payment", "ऑनलाइन भुगतान", "ஆன்லைன் கட்டணம்")
    elif day or slots or action == "reattempt":
        if action != "reattempt":
            body = {"note": ""}
        action = "reattempt"
        if day:
            body["date"] = day.isoformat()
        if len(slots) == 1:
            body["slot"] = slots[0]
        if len(slots) > 1:
            body.pop("slot", None)
        if "date" in body and not valid_day(date.fromisoformat(body["date"]), today):
            body.pop("date")
            return say(lang, "Choose today or the next three days, excluding Sunday.",
                       "Aaj se 3 din tak ka din chunein, Sunday chhodkar.",
                       "आज से तीन दिन के अंदर का दिन चुनें, रविवार छोड़कर।",
                       "இன்று முதல் மூன்று நாட்களுக்குள் ஞாயிறு தவிர ஒரு நாளைத் தேர்ந்தெடுக்கவும்."), {"action": action, "body": body}, None
        if "date" not in body or "slot" not in body:
            return opening("FUTURE_DELIVERY_REQUESTED", lang), {"action": action, "body": body}, None
        summary = body["date"] + " " + say(lang, *SLOTS[body["slot"]])
    elif action == "address" or reason == "ADDRESS_ISSUE" or re.search(r"\b\d{6}\b", value):
        body = address(text, body if action == "address" else {}, city)
        action = "address"
        pending = {"action": action, "body": body}
        if "pincode" in body and (not re.fullmatch("[1-9][0-9]{5}", body["pincode"]) or not serviceable(body["pincode"])):
            body.pop("pincode")
            return say(lang, "Please send another serviceable six-digit PIN.", "Doosra valid 6 digit PIN bhejiye.",
                       "दूसरा मान्य छह अंकों का पिन भेजें।", "வேறு செல்லுபடியாகும் ஆறு இலக்க பின்கோடு அனுப்பவும்."), pending, None
        if not all(body.get(key) for key in ("line1", "landmark", "pincode", "city")):
            return opening("ADDRESS_ISSUE", lang), pending, None
        summary = ", ".join(body[key] for key in ("line1", "landmark", "city", "pincode"))
    else:
        return opening(reason, lang), {}, None
    question = say(lang, "Confirm?", "Pakka hai?", "पुष्टि करें?", "உறுதி செய்கிறீர்களா?")
    return f"{summary}. {question}", {"action": action, "body": body, "ready": True}, None
