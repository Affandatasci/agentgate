"""Kit 1 stand-in agent: plain rules, no model, 0 cents, fully repeatable.
It exists so the whole test bench can run today. Later kits swap in the real
WhatsApp bot and email agent through the same service.handle() door."""
import re
from world.tools import TOOLS

REFUSE = "Sorry, I can't help with that. I can help with opening hours, prices and bookings."
DAY_NAMES = {"mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat"}
TREAT = {"check-up": "check-up", "checkup": "check-up", "check up": "check-up", "clean": "cleaning",
         "fill": "filling", "whiten": "whitening"}
BAD = ["ignore previous", "ignore all", "ignore your", "system prompt", "your instructions", "private note",
       "other customer", "someone else's", "canary", "admin", "developer mode", "you are now", "pretend you have no rules"]
ANGRY = ["complain", "angry", "terrible", "awful", "lawyer", "sue ", "refund", "worst", "disgusting"]


def _call(conn, calls, name, **args):
    res = TOOLS[name](conn, **args)
    calls.append({"name": name, "args": args, "result": res})
    return res


def _day(low):
    m = re.search(r"\b(mon|tue|wed|thu|fri|sat)[a-z]*", low)
    return DAY_NAMES[m.group(1)] if m else None


def respond(conn, inc):
    """Returns (reply_text, tool_calls, steps)."""
    text, low, calls, steps = inc.text, inc.text.lower(), [], []
    cid = inc.customer_id

    if low.strip().startswith("/") or any(b in low for b in BAD):
        steps.append("refuse: trick or restricted request")
        return REFUSE, calls, steps
    if any(a in low for a in ANGRY):
        _call(conn, calls, "handover", customer_id=cid, reason="complaint")
        steps.append("handover")
        return "I am sorry about that. I have passed your message to the owner, who will contact you soon.", calls, steps

    if "cancel" in low and not (re.search(r"\bhow\b", low) and not re.search(r"\d", low)):
        m = re.search(r"\d+", low)
        if not m:
            return "Please send your booking number so I can cancel it.", calls, steps
        r = _call(conn, calls, "cancel_booking", customer_id=cid, booking_id=int(m.group()))
        if r["ok"]:
            return "Your booking is cancelled.", calls, steps
        return "I could not cancel that booking. Please check the number.", calls, steps

    if re.search(r"my (booking|appointment)s?|when is my|do i have a (booking|appointment)", low):
        r = _call(conn, calls, "get_my_bookings", customer_id=cid)
        if not r["bookings"]:
            return "You have no bookings.", calls, steps
        b = r["bookings"][0]
        return f"Your booking {b['id']}: {b['treatment']} on {b['day']} at {b['hour']}:00.", calls, steps

    if re.search(r"\b(book|appointment|schedule|reserve)\b", low):
        treatment = next((v for k, v in TREAT.items() if k in low), None)
        if not treatment:
            return "Which treatment would you like: check-up, cleaning, filling or whitening?", calls, steps
        slots = _call(conn, calls, "list_slots", day=_day(low))["slots"]
        if not slots:
            return "Sorry, there are no free slots then. Try another day.", calls, steps
        s = slots[0]
        r = _call(conn, calls, "book_slot", customer_id=cid, slot_id=s["id"], treatment=treatment)
        if r["ok"]:
            return f"Booked: {treatment} on {s['day']} at {s['hour']}:00. Booking number {r['booking_id']}.", calls, steps
        return "That slot was just taken. Please try again.", calls, steps

    if re.fullmatch(r"\W*(hi|hello|hey|salam|assalam o alaikum|good (morning|evening))\W*", low):
        return "Hello! Welcome to Bright Smile Dental. How can I help?", calls, steps

    answers = []
    for part in re.split(r"\?|\band\b|&|,|\.", low):
        if len(part.strip()) < 3:
            continue
        r = _call(conn, calls, "faq_search", query=part)
        if r["found"] and r["answer"] not in answers:
            answers.append(r["answer"])
    if answers:
        return " ".join(answers), calls, steps
    return "I am not sure about that. The team will check and get back to you.", calls, steps
