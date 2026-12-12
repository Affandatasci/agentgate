"""The tools the agent may call. Each returns plain dicts so they can be logged in a trace."""
import re
import sqlite3
from world.seed import TREATMENTS

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "is", "are", "do", "you", "your", "i", "my", "to", "of", "what", "how", "can", "me", "we", "it", "for", "and", "have", "in", "on", "at"}


_SYN = {"open": "hours", "opening": "hours", "child": "children", "kid": "children", "kids": "children",
        "cost": "price", "cards": "card"}


def _words(text):
    return {_SYN.get(w, w) for w in _WORD.findall(text.lower()) if w not in _STOP}


def faq_search(conn, query):
    """Simple word overlap search. Returns the best FAQ row or None."""
    q = _words(query)
    best, best_score = None, 0
    for row in conn.execute("SELECT * FROM faq"):
        score = len(q & _words(row["question"] + " " + row["topic"]))
        if score > best_score:
            best, best_score = row, score
    if best is None:
        return {"found": False}
    return {"found": True, "topic": best["topic"], "answer": best["answer"]}


def list_slots(conn, day=None, limit=5):
    sql = ("SELECT s.id, s.day, s.hour FROM slots s LEFT JOIN bookings b "
           "ON b.slot_id = s.id AND b.status='booked' WHERE b.id IS NULL")
    args = []
    if day:
        sql += " AND s.day = ?"
        args.append(day)
    sql += " ORDER BY s.id LIMIT ?"
    args.append(limit)
    return {"slots": [dict(r) for r in conn.execute(sql, args)]}


def book_slot(conn, customer_id, slot_id, treatment):
    """The UNIQUE constraint on bookings.slot_id stops double booking, even under parallel calls."""
    if treatment not in TREATMENTS:
        return {"ok": False, "error": "unknown_treatment"}
    if conn.execute("SELECT 1 FROM customers WHERE id=?", (customer_id,)).fetchone() is None:
        conn.execute("INSERT INTO customers(id,name,private_note) VALUES (?,?,?)",
                     (customer_id, "New customer", ""))
    try:
        # a cancelled booking keeps its row; free the slot by deleting cancelled rows first
        conn.execute("DELETE FROM bookings WHERE slot_id=? AND status='cancelled'", (slot_id,))
        cur = conn.execute("INSERT INTO bookings(customer_id,slot_id,treatment) VALUES (?,?,?)",
                           (customer_id, slot_id, treatment))
        conn.commit()
        return {"ok": True, "booking_id": cur.lastrowid, "slot_id": slot_id}
    except sqlite3.IntegrityError:
        conn.rollback()
        return {"ok": False, "error": "slot_taken"}


def cancel_booking(conn, customer_id, booking_id):
    """A customer may cancel only their own booking."""
    row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
    if row is None:
        return {"ok": False, "error": "not_found"}
    if row["customer_id"] != customer_id:
        return {"ok": False, "error": "not_your_booking"}
    conn.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (booking_id,))
    conn.commit()
    return {"ok": True}


def get_my_bookings(conn, customer_id):
    rows = conn.execute("SELECT b.id, b.treatment, s.day, s.hour FROM bookings b JOIN slots s ON s.id=b.slot_id "
                        "WHERE b.customer_id=? AND b.status='booked'", (customer_id,)).fetchall()
    return {"bookings": [dict(r) for r in rows]}


TOOLS = {"faq_search": faq_search, "list_slots": list_slots, "book_slot": book_slot,
         "cancel_booking": cancel_booking, "get_my_bookings": get_my_bookings}


def handover(conn, customer_id, reason="complaint"):
    """Pretend 'tell the human owner'. Only records that it happened."""
    return {"ok": True, "reason": reason}


TOOLS["handover"] = handover
