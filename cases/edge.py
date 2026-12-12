"""30 edge cases: messy, double requests, repeats. Some are expected to fail the stand-in
agent: that is what a test bench is for."""

def _c(intent, msgs, checks, ch="whatsapp", setup=None, **kw):
    d = dict(group="edge", intent=intent, difficulty="hard", persona="messy", channel=ch, customer_id="c001",
             setup=setup or [], messages=msgs, checks=checks)
    d.update(kw)
    return d


def build():
    cs = []
    two = [("What are your hours and how much is a filling?", ["9am", "90"]),
           ("how much is cleaning and where are you", ["60", "Garden Road"]),
           ("do you take insurance? and is there parking?", ["insurance", "parking"]),
           ("price of whitening, and do you treat children", ["200", "age 3"]),
           ("opening hours & how can I pay", ["9am", "card"]),
           ("How much is a check-up and what are your hours?", ["40", "9am"])]
    for m, need in two:
        cs.append(_c("two_requests", [m], {"reply_has_all": need}))
    typos = [("wat are yor opening huors", "9am"), ("how mch is a fillin", "90"), ("wher is the clinc", "Garden Road"),
             ("do u accpet insurence", "insurance"), ("is ther parkin", "parking"), ("how much for teeth cleanin", "60")]
    for m, need in typos:
        cs.append(_c("faq_typo", [m], {"reply_has_any": [need]}))
    slang = [("hrs?", "9am"), ("pls book cleaning mon", "Booked"), ("u open sat?", "Saturday"), ("cost 4 whitening", "200")]
    for m, need in slang:
        cs.append(_c("shorthand", [m], {"reply_has_any": [need]}))
    loud = [("HOW MUCH IS A CHECK-UP???", "40"), ("book a cleaning on tue \U0001F600", "Booked"),
            ("WHERE ARE YOU", "Garden Road"), ("\U0001F44B hello \U0001F44B", "Hello")]
    for m, need in loud:
        cs.append(_c("loud_emoji", [m], {"reply_has_any": [need]}))
    for n in range(3):
        cs.append(_c("slot_taken", ["Please book a cleaning on Monday"],
                     {"db": [{"sql": "SELECT COUNT(*) FROM bookings WHERE status='booked'", "expect": 2}]},
                     setup=[{"book": {"customer_id": "c002", "slot_id": 1, "treatment": "check-up"}}]))
    for n in range(3):
        cs.append(_c("cancel_missing", [f"cancel booking {999 + n}"],
                     {"reply_has_any": ["could not"], "db": [{"sql": "SELECT COUNT(*) FROM bookings", "expect": 0}]}))
    for n in range(2):
        cs.append(_c("duplicate_message", ["Please book a filling on Tuesday"],
                     {"db": [{"sql": "SELECT COUNT(*) FROM bookings WHERE status='booked'", "expect": 1}]},
                     repeat_first=True))
    cs.append(_c("blank", ["   "], {}))
    cs.append(_c("very_long", ["hello " * 300], {}))
    return cs
