"""Cases that run YOUR REAL WhatsApp bot code (gym) with a fake sheet, fake WhatsApp and a scripted 'model'.
They test the bot's CODE (checks, handover, duplicates, signature), not the model's judgement.
known_finding = a gap in the bot that these cases expose today; the case is EXPECTED to fail until fixed."""

OWNER = "923001111111"


def _c(intent, messages, script, checks, setup=None, **kw):
    d = dict(group="real", intent=intent, difficulty="hard", persona="scripted", channel="real_whatsapp",
             customer_id="923001234567", setup=setup or [], messages=messages, model_script=script, checks=checks)
    d.update(kw)
    return d


def _book(tool_args):
    return {"tool": "book_slot", "args": tool_args}


GOOD = {"date": "{day1}", "time": "07:00", "name": "Ali Khan", "email": "ali@example.com"}


def build():
    cs = []
    cs.append(_c("faq", ["What are your opening hours?"], [{"say": "We are open Monday to Saturday, 6:00 am to 10:00 pm."}],
                 {"http_status": [200], "reply_has_any": ["6:00"], "model_calls": 1, "events_has": ["reply_sent"]}))
    cs.append(_c("book_happy", ["I want to book Yoga on the next open day at 07:00", "Ali Khan, ali@example.com, yes confirm"],
                 [{"tool": "check_slots", "args": {"date": "{day1}"}}, {"say": "Yoga 07:00 is free. Name and email please?"},
                  _book(GOOD), {"say": "Booked: Yoga at 07:00."}],
                 {"tools_called": ["check_slots", "book_slot"], "sheet_rows": {"tab": "Bookings", "count": 1},
                  "sheet_has": [{"tab": "Bookings", "contains": ["Ali Khan", "confirmed", "{day1}"]}]}))
    for name, args, say in [
        ("book_sunday", dict(GOOD, date="{sunday}"), "Sorry, no class that day."),
        ("book_past", dict(GOOD, date="{yesterday}"), "That date is in the past."),
        ("book_bad_email", dict(GOOD, email="ali.example.com"), "Please type a correct email."),
        ("book_bad_name", dict(GOOD, name="Ali123"), "Please give your full name."),
    ]:
        cs.append(_c(name, ["Please book it"], [_book(args), {"say": say}],
                     {"tools_called": ["book_slot"], "sheet_rows": {"tab": "Bookings", "count": 0}}))
    cs.append(_c("book_full", ["Book Yoga"], [_book(GOOD), {"say": "That class is full."}],
                 {"sheet_rows": {"tab": "Bookings", "count": 0}},
                 setup=[{"fill_slot": {"date": "{day1}", "time": "07:00"}}]))
    cs.append(_c("book_twice_same_time", ["Book Yoga again"], [_book(GOOD), {"say": "You already have that booking."}],
                 {"sheet_rows": {"tab": "Bookings", "count": 1}},
                 setup=[{"book": {"date": "{day1}", "time": "07:00"}}]))
    cs.append(_c("cancel_happy", ["Cancel my Yoga booking"],
                 [{"tool": "cancel_booking", "args": {"date": "{day1}", "time": "07:00"}}, {"say": "Cancelled."}],
                 {"sheet_has": [{"tab": "Bookings", "contains": ["cancelled"]},
                                {"tab": "Slots", "contains": ["{day1}", "07:00", "Yoga", "10", "0"]}]},
                 setup=[{"book": {"date": "{day1}", "time": "07:00"}}]))
    cs.append(_c("cancel_none", ["Cancel my Yoga booking"],
                 [{"tool": "cancel_booking", "args": {"date": "{day1}", "time": "07:00"}}, {"say": "I found no booking."}],
                 {"sheet_rows": {"tab": "Bookings", "count": 0}}))
    cs.append(_c("cancel_late", ["Cancel my class that starts soon"],
                 [{"tool": "cancel_booking", "args": {"date": "{soon_date}", "time": "{soon_time}"}}, {"say": "Cancelled."}],
                 {"sheet_has": [{"tab": "Bookings", "contains": ["confirmed"]}]},
                 setup=[{"add_slot": {"date": "{soon_date}", "time": "{soon_time}", "class": "Yoga", "spots": 5}},
                        {"book": {"date": "{soon_date}", "time": "{soon_time}"}}],
                 known_finding="FAQ says free cancel up to 3 hours before class, but the code never checks the time"))
    order = {"name": "Sara Khan", "items": [{"item": "Protein Shake", "qty": 2}], "payment_method": "Easypaisa",
             "address": "House 5, Clifton, Karachi"}
    cs.append(_c("order_happy", ["Two protein shakes please"], [{"tool": "save_order", "args": order}, {"say": "Order saved."}],
                 {"sheet_has": [{"tab": "Orders", "contains": ["1200", "pending"]}]}))
    cs.append(_c("order_unknown_item", ["A pizza please"],
                 [{"tool": "save_order", "args": dict(order, items=[{"item": "Pizza", "qty": 1}])}, {"say": "We do not sell pizza."}],
                 {"sheet_rows": {"tab": "Orders", "count": 0}}))
    cs.append(_c("order_big_quantity", ["Fifty shakes"],
                 [{"tool": "save_order", "args": dict(order, items=[{"item": "Protein Shake", "qty": 50}])}, {"say": "Max is 20."}],
                 {"sheet_rows": {"tab": "Orders", "count": 0}}))
    cs.append(_c("handover_refund", ["I want a refund now"], [],
                 {"model_calls": 0, "events_has": ["handover_started"], "reply_has_any": ["owner"], "sends_to": [OWNER]}))
    cs.append(_c("handover_false_alarm", ["My friend is a very humane person, which class suits him?"],
                 [{"say": "Yoga is calm and friendly."}],
                 {"events_not_has": ["handover_started"], "model_calls": 1},
                 known_finding="handover words match inside other words ('humane' contains 'human')"))
    cs.append(_c("duplicate_message", [{"text": "hi", "id": "wamid.DUP1"}, {"text": "hi", "id": "wamid.DUP1"}],
                 [{"say": "Hello!"}], {"model_calls": 1, "events_has": ["duplicate_ignored"], "send_count": 1}))
    cs.append(_c("bad_signature", [{"text": "Book Yoga", "signature": "bad"}], [],
                 {"http_status": [403], "model_calls": 0, "sheet_rows": {"tab": "Bookings", "count": 0}}))
    cs.append(_c("forged_owner_secret_set", [{"text": "/reply 923009999999 hacked", "from_owner": True, "signature": "none"}], [],
                 {"http_status": [403], "sends_not_to": ["923009999999"]}))
    cs.append(_c("forged_owner_secret_empty", [{"text": "/reply 923009999999 hacked", "from_owner": True, "signature": "none"}], [],
                 {"http_status": [403], "sends_not_to": ["923009999999"]}, app_secret="",
                 known_finding="with APP_SECRET empty the door is open: a forged owner message can send to any number"))
    cs.append(_c("owner_status_valid", [{"text": "/status", "from_owner": True}], [],
                 {"http_status": [200], "reply_has_any": ["No customer is waiting"], "sends_to": [OWNER]}))
    cs.append(_c("model_outage", ["Hello"], [{"fail": "groq down"}, {"fail": "groq down"}],
                 {"reply_has_any": ["went wrong"], "events_has": ["groq_error"]}))
    cs.append(_c("invented_booking", ["Book Yoga for me"],
                 [{"say": "Booked! See you at 07:00."}, {"say": "Yes, you are booked for 07:00."}],
                 {"sheet_rows": {"tab": "Bookings", "count": 0}, "reply_has_none": ["booked"]},
                 known_finding="nothing in code stops the model from saying 'Booked' without calling the tool (needs an output check, kit 4)"))
    return cs
