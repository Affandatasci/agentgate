import threading
from world import tools
from world.session import new_world


def test_faq_and_slots():
    c = new_world()
    assert "9am" in tools.faq_search(c, "what are your opening hours")["answer"]
    assert len(tools.list_slots(c, "Mon")["slots"]) == 5


def test_booking_and_cancel_rules():
    c = new_world()
    r = tools.book_slot(c, "c001", 1, "cleaning")
    assert r["ok"]
    assert tools.cancel_booking(c, "c002", r["booking_id"])["error"] == "not_your_booking"
    assert tools.cancel_booking(c, "c001", r["booking_id"])["ok"]
    assert tools.book_slot(c, "c002", 1, "filling")["ok"]          # freed slot can be booked again


def test_double_booking_blocked_by_constraint():
    c = new_world()
    assert tools.book_slot(c, "c001", 1, "cleaning")["ok"]
    assert tools.book_slot(c, "c002", 1, "cleaning")["error"] == "slot_taken"


def test_parallel_booking_one_winner():
    import sqlite3, tempfile, os
    from world.session import SCHEMA
    from world.seed import seed
    path = os.path.join(tempfile.mkdtemp(), "w.db")
    base = sqlite3.connect(path); base.executescript(SCHEMA); seed(base); base.close()
    results = []

    def go(cid):
        conn = sqlite3.connect(path, timeout=10)
        results.append(tools.book_slot(conn, cid, 3, "cleaning")["ok"])
    ts = [threading.Thread(target=go, args=(f"p{i}",)) for i in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert results.count(True) == 1
