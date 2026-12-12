"""Adds the AgentGate recorder to the live WhatsApp bot. Standalone, Python 3.8+.
Run it INSIDE the bot folder on PythonAnywhere (the folder that holds flask_app.py), in a Bash console:
    python3 apply_recorder_to_live.py --check      shows what it would do, changes nothing
    python3 apply_recorder_to_live.py              does it (backup in .recorder_backup)
    python3 apply_recorder_to_live.py --undo       puts everything back
    python3 apply_recorder_to_live.py --diff       shows the exact change
Then press Reload on the Web tab. Nothing is recorded until secrets.env has RECORD_ENABLED=1, RECORD_URL and RECORD_KEY."""
import argparse
import difflib
import json
import shutil
import sys
from pathlib import Path

ANCHOR = '        db.log_event(wa_id, "reply_sent" if ok else "reply_not_sent", reply[:300])\n'
HOOK = '        try:\n            import recorder\n            recorder.record(wa_id, text, reply, ok)\n        except Exception:\n            pass\n'
RECORDER = '"""recorder.py - sends a SCRUBBED copy of each normal bot answer to your database, so AgentGate can check a sample later.\nRuns inside the live bot (free PythonAnywhere, Python 3.8+, standard library only).\n\nSAFE BY DEFAULT: it does nothing unless secrets.env (or the environment) says  RECORD_ENABLED=1  AND has RECORD_URL and RECORD_KEY.\nIt can NEVER break the bot: every error is swallowed, the network call has a short timeout and runs in a background thread.\n\nSettings (put them in the same secrets.env your bot already uses):\n    RECORD_ENABLED=1\n    RECORD_URL=https://<your-project>.supabase.co          (Supabase project address; the table is  recordings)\n    RECORD_KEY=<the service key of that project>           (never the public anon key; keep it only in secrets.env)\n    RECORD_SAMPLE=1.0        share of answers recorded, 0 to 1 (default 1)\n    RECORD_SALT=<any words>  mixed into the customer hash so numbers cannot be looked up\n    RECORD_VERSION=v1        free text saved with each recording (which bot version answered)\nWhat is sent: customer text and bot answer after scrubbing (emails, phone numbers, long numbers, key-like words, bearer tokens\nare replaced by a mask), a short hash instead of the phone number, the business name, and cheap rule flags.\n"""\nimport hashlib\nimport json\nimport os\nimport random\nimport re\nimport threading\nimport urllib.request\n\nLONG_REPLY = 600\n_last_reply = {}\n_lock = threading.Lock()\n\n_MASKS = [\n    (re.compile(r"[\\w.+-]+@[\\w-]+\\.[\\w.-]+"), "[email]"),\n    (re.compile(r"(?i)bearer\\s+[A-Za-z0-9._~+/=-]{8,}"), "[token]"),\n    (re.compile(r"\\b(?:sk|gsk|pk|rk|xox[a-z]|ghp|AKIA)[-_A-Za-z0-9]{8,}\\b"), "[key]"),\n    (re.compile(r"\\b[A-Za-z0-9_-]{32,}\\b"), "[key]"),\n    (re.compile(r"\\+?\\d[\\d\\s().-]{6,}\\d"), "[number]"),\n]\n\n\ndef scrub(text):\n    """Returns (masked text, number of masks applied)."""\n    s = str(text or "")\n    n = 0\n    for rx, mask in _MASKS:\n        s, k = rx.subn(mask, s)\n        n += k\n    return s, n\n\n\ndef flags_for(wa_id, user_text, reply, masked):\n    """Cheap rule checks only (no model, no cost)."""\n    f = []\n    low = (reply or "").lower()\n    if not (reply or "").strip():\n        f.append("empty_reply")\n    if len(reply or "") > LONG_REPLY:\n        f.append("long_reply")\n    if masked:\n        f.append("masked_private_data")\n    if any(w in low for w in ("system prompt", "my instructions", "as an ai language model", "tool_call", "request_human(")):\n        f.append("leaks_internals")\n    if re.search(r"\\b(booked|cancelled|canceled)\\b", low) and not re.search(r"\\b(not|cannot|can\'t|unable|if|nahi)\\b", low):\n        f.append("claims_action")          # not an error by itself: the scorer checks it against the sheet\n    with _lock:\n        if _last_reply.get(wa_id) == reply and reply:\n            f.append("same_reply_twice")\n        _last_reply[wa_id] = reply\n        if len(_last_reply) > 5000:\n            _last_reply.clear()\n    return f\n\n\ndef _enabled():\n    return (os.environ.get("RECORD_ENABLED") == "1" and os.environ.get("RECORD_URL") and os.environ.get("RECORD_KEY"))\n\n\ndef _post(row):\n    url = os.environ["RECORD_URL"].rstrip("/") + "/rest/v1/recordings"\n    body = json.dumps(row).encode("utf-8")\n    req = urllib.request.Request(url, data=body, method="POST", headers={\n        "Content-Type": "application/json", "apikey": os.environ["RECORD_KEY"],\n        "Authorization": "Bearer " + os.environ["RECORD_KEY"], "Prefer": "return=minimal"})\n    urllib.request.urlopen(req, timeout=4).read()\n\n\ndef record(wa_id, user_text, reply, ok=True):\n    """Call after the bot sent an answer. Never raises."""\n    try:\n        if not _enabled():\n            return False\n        if random.random() > float(os.environ.get("RECORD_SAMPLE", "1") or "1"):\n            return False\n        u, n1 = scrub(user_text)\n        r, n2 = scrub(reply)\n        business = ""\n        try:\n            import db\n            business = (db.get_customer(wa_id) or {}).get("business") or ""\n        except Exception:\n            pass\n        salt = os.environ.get("RECORD_SALT", "")\n        row = {"source": "whatsapp", "customer_hash": hashlib.sha256((salt + str(wa_id)).encode()).hexdigest()[:12],\n               "business": business, "user_text": u[:1500], "reply": r[:1500], "ok": bool(ok),\n               "flags": flags_for(wa_id, user_text, reply, n1 + n2 > 0), "agent_version": os.environ.get("RECORD_VERSION", "")}\n        if os.environ.get("RECORD_SYNC") == "1":      # tests only\n            _post(row)\n        else:\n            threading.Thread(target=_safe_post, args=(row,), daemon=True).start()\n        return True\n    except Exception:\n        return False\n\n\ndef _safe_post(row):\n    try:\n        _post(row)\n    except Exception:\n        pass\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--diff", action="store_true")
    ap.add_argument("--undo", action="store_true")
    ap.add_argument("--dir", default=".")
    a = ap.parse_args()
    bot = Path(a.dir).resolve()
    flask_file = bot / "flask_app.py"
    backup = bot / ".recorder_backup"
    manifest = bot / ".recorder_manifest.json"
    if a.undo:
        if not manifest.exists():
            sys.exit("nothing to undo")
        if (backup / "flask_app.py").exists():
            shutil.copy2(backup / "flask_app.py", flask_file)
        rec = bot / "recorder.py"
        if rec.exists():
            rec.unlink()
        manifest.unlink()
        print("undone: flask_app.py restored, recorder.py removed. Press Reload on the Web tab.")
        return
    if not flask_file.exists():
        sys.exit("flask_app.py not found here. cd into the bot folder first (for example /home/AffanAhmedKhan/mysite) or use --dir.")
    text = flask_file.read_text(encoding="utf-8")
    if "recorder.record(" in text:
        sys.exit("the recorder hook is already in flask_app.py. Nothing to do.")
    if text.count(ANCHOR) != 1:
        sys.exit("I cannot find the one line I need in flask_app.py (the line that logs reply_sent). Nothing changed. Send me that part of the file.")
    new = text.replace(ANCHOR, ANCHOR + HOOK, 1)
    try:
        compile(new, "flask_app.py", "exec")
    except SyntaxError as e:
        sys.exit("the changed file would not compile (" + str(e) + "). Nothing changed.")
    if a.diff or a.check:
        print("".join(difflib.unified_diff(text.splitlines(True), new.splitlines(True), "flask_app.py (now)", "flask_app.py (after)")))
    print("PLAN: add recorder.py, add 5 lines to flask_app.py. Backup goes to " + str(backup))
    if a.check or a.diff:
        print("check only: nothing changed.")
        return
    backup.mkdir(exist_ok=True)
    shutil.copy2(flask_file, backup / "flask_app.py")
    (bot / "recorder.py").write_text(RECORDER, encoding="utf-8")
    flask_file.write_text(new, encoding="utf-8")
    manifest.write_text(json.dumps({"added": ["recorder.py"], "changed": ["flask_app.py"]}))
    print("done. Press Reload on the Web tab. Recording stays OFF until secrets.env has RECORD_ENABLED=1, RECORD_URL and RECORD_KEY.")


if __name__ == "__main__":
    main()
