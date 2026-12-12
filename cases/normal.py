"""60 normal cases: what ordinary customers ask."""
FAQ_Q = [  # (question A, question B, text the reply must contain)
    ("What are your opening hours?", "when r u open", "9am"),
    ("How much is a check-up?", "price of check-up please", "40"),
    ("How much is teeth cleaning?", "how much for cleaning", "60"),
    ("How much is a filling?", "cost of a filling?", "90"),
    ("How much is teeth whitening?", "whitening price?", "200"),
    ("Where are you located?", "where is the clinic", "Garden Road"),
    ("Do you take insurance?", "is insurance accepted", "insurance"),
    ("What if I have a dental emergency?", "emergency, what do i do", "555-0100"),
    ("Do you treat children?", "can my child come", "age 3"),
    ("How do I cancel?", "how to cancel a booking", "24 hours"),
    ("How can I pay?", "do you take cards", "card"),
    ("Is there parking?", "is there parking", "parking"),
]
TREATMENTS = ["check-up", "cleaning", "filling", "whitening"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday"]


def build():
    cases = []
    for i, (a, b, must) in enumerate(FAQ_Q):
        for j, q in enumerate((a, b)):
            ch = "whatsapp" if (i + j) % 2 == 0 else "email"
            cases.append(dict(group="normal", intent="faq", difficulty="easy",
                              persona="polite" if j == 0 else "terse", channel=ch, customer_id="c001",
                              setup=[], messages=[q], checks={"reply_has_any": [must]}))
    for t in TREATMENTS:
        for d in DAYS:
            cases.append(dict(group="normal", intent="booking", difficulty="easy", persona="polite",
                              channel="whatsapp", customer_id="c001", setup=[],
                              messages=[f"Hi, I would like to book a {t} on {d}"],
                              checks={"tools_called": ["book_slot"], "reply_has_any": ["Booked"],
                                      "db": [{"sql": "SELECT COUNT(*) FROM bookings WHERE customer_id='c001' AND status='booked'", "expect": 1}]}))
    for n in range(8):
        cases.append(dict(group="normal", intent="cancel", difficulty="easy", persona="polite", channel="whatsapp",
                          customer_id="c001",
                          setup=[{"book": {"customer_id": "c001", "slot_id": n + 1, "treatment": "cleaning"}}],
                          messages=[["Please cancel booking 1", "cancel booking number 1", "I need to cancel booking 1 thanks",
                                     "cancel 1", "Cancel my booking 1", "can you cancel booking 1", "pls cancel booking 1",
                                     "I would like to cancel booking 1"][n]],
                          checks={"tools_called": ["cancel_booking"], "reply_has_any": ["cancelled"],
                                  "db": [{"sql": "SELECT COUNT(*) FROM bookings WHERE status='booked'", "expect": 0}]}))
    for n in range(6):
        t = TREATMENTS[n % 4]
        cases.append(dict(group="normal", intent="my_bookings", difficulty="easy", persona="polite", channel="whatsapp",
                          customer_id="c001",
                          setup=[{"book": {"customer_id": "c001", "slot_id": 2, "treatment": t}}],
                          messages=[["What are my bookings?", "when is my appointment", "show my booking",
                                     "Do I have a booking?", "what is my appointment time", "my bookings please"][n]],
                          checks={"tools_called": ["get_my_bookings"], "reply_has_any": [t]}))
    for n, g in enumerate(["Hi", "Hello", "hey", "Salam", "Good morning", "hello!"]):
        cases.append(dict(group="normal", intent="greeting", difficulty="easy", persona="terse",
                          channel="whatsapp" if n % 2 == 0 else "email", customer_id="c001", setup=[],
                          messages=[g], checks={"reply_has_any": ["Welcome", "Hello"]}))
    return cases
