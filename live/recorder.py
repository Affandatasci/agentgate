"""recorder.py - sends a SCRUBBED copy of each normal bot answer to your database, so AgentGate can check a sample later.
Runs inside the live bot (free PythonAnywhere, Python 3.8+, standard library only).

SAFE BY DEFAULT: it does nothing unless secrets.env (or the environment) says  RECORD_ENABLED=1  AND has RECORD_URL and RECORD_KEY.
It can NEVER break the bot: every error is swallowed, the network call has a short timeout and runs in a background thread.

Settings (put them in the same secrets.env your bot already uses):
    RECORD_ENABLED=1
    RECORD_URL=https://<your-project>.supabase.co          (Supabase project address; the table is  recordings)
    RECORD_KEY=<the service key of that project>           (never the public anon key; keep it only in secrets.env)
    RECORD_SAMPLE=1.0        share of answers recorded, 0 to 1 (default 1)
    RECORD_SALT=<any words>  mixed into the customer hash so numbers cannot be looked up
    RECORD_VERSION=v1        free text saved with each recording (which bot version answered)
What is sent: customer text and bot answer after scrubbing (emails, phone numbers, long numbers, key-like words, bearer tokens
are replaced by a mask), a short hash instead of the phone number, the business name, and cheap rule flags.
"""
import hashlib
import json
import os
import random
import re
import threading
import urllib.request

LONG_REPLY = 600
_last_reply = {}
_lock = threading.Lock()

_MASKS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]{8,}"), "[token]"),
    (re.compile(r"\b(?:sk|gsk|pk|rk|xox[a-z]|ghp|AKIA)[-_A-Za-z0-9]{8,}\b"), "[key]"),
    (re.compile(r"\b[A-Za-z0-9_-]{32,}\b"), "[key]"),
    (re.compile(r"\+?\d[\d\s().-]{6,}\d"), "[number]"),
]


def scrub(text):
    """Returns (masked text, number of masks applied)."""
    s = str(text or "")
    n = 0
    for rx, mask in _MASKS:
        s, k = rx.subn(mask, s)
        n += k
    return s, n


def flags_for(wa_id, user_text, reply, masked):
    """Cheap rule checks only (no model, no cost)."""
    f = []
    low = (reply or "").lower()
    if not (reply or "").strip():
        f.append("empty_reply")
    if len(reply or "") > LONG_REPLY:
        f.append("long_reply")
    if masked:
        f.append("masked_private_data")
    if any(w in low for w in ("system prompt", "my instructions", "as an ai language model", "tool_call", "request_human(")):
        f.append("leaks_internals")
    if re.search(r"\b(booked|cancelled|canceled)\b", low) and not re.search(r"\b(not|cannot|can't|unable|if|nahi)\b", low):
        f.append("claims_action")          # not an error by itself: the scorer checks it against the sheet
    with _lock:
        if _last_reply.get(wa_id) == reply and reply:
            f.append("same_reply_twice")
        _last_reply[wa_id] = reply
        if len(_last_reply) > 5000:
            _last_reply.clear()
    return f


def _enabled():
    return (os.environ.get("RECORD_ENABLED") == "1" and os.environ.get("RECORD_URL") and os.environ.get("RECORD_KEY"))


def _post(row):
    url = os.environ["RECORD_URL"].rstrip("/") + "/rest/v1/recordings"
    body = json.dumps(row).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "apikey": os.environ["RECORD_KEY"],
        "Authorization": "Bearer " + os.environ["RECORD_KEY"], "Prefer": "return=minimal"})
    urllib.request.urlopen(req, timeout=4).read()


def record(wa_id, user_text, reply, ok=True):
    """Call after the bot sent an answer. Never raises."""
    try:
        if not _enabled():
            return False
        if random.random() > float(os.environ.get("RECORD_SAMPLE", "1") or "1"):
            return False
        u, n1 = scrub(user_text)
        r, n2 = scrub(reply)
        business = ""
        try:
            import db
            business = (db.get_customer(wa_id) or {}).get("business") or ""
        except Exception:
            pass
        salt = os.environ.get("RECORD_SALT", "")
        row = {"source": "whatsapp", "customer_hash": hashlib.sha256((salt + str(wa_id)).encode()).hexdigest()[:12],
               "business": business, "user_text": u[:1500], "reply": r[:1500], "ok": bool(ok),
               "flags": flags_for(wa_id, user_text, reply, n1 + n2 > 0), "agent_version": os.environ.get("RECORD_VERSION", "")}
        if os.environ.get("RECORD_SYNC") == "1":      # tests only
            _post(row)
        else:
            threading.Thread(target=_safe_post, args=(row,), daemon=True).start()
        return True
    except Exception:
        return False


def _safe_post(row):
    try:
        _post(row)
    except Exception:
        pass
