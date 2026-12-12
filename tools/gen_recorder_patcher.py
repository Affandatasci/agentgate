"""Generates live/apply_recorder_to_live.py: a standalone patcher (Python 3.8+) that adds the recorder to the LIVE bot.
    python -m tools.gen_recorder_patcher
The patcher puts recorder.py next to flask_app.py and adds one guarded call after the line that logs 'reply_sent'.
With nothing set in secrets.env the recorder does nothing."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANCHOR = '        db.log_event(wa_id, "reply_sent" if ok else "reply_not_sent", reply[:300])\n'
HOOK = ('        try:\n'
        '            import recorder\n'
        '            recorder.record(wa_id, text, reply, ok)\n'
        '        except Exception:\n'
        '            pass\n')

TEMPLATE = r'''"""Adds the AgentGate recorder to the live WhatsApp bot. Standalone, Python 3.8+.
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

ANCHOR = %(anchor)r
HOOK = %(hook)r
RECORDER = %(recorder)r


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
'''


def build():
    src = TEMPLATE % {"anchor": ANCHOR, "hook": HOOK, "recorder": (ROOT / "live" / "recorder.py").read_text(encoding="utf-8")}
    out = ROOT / "live" / "apply_recorder_to_live.py"
    out.write_text(src, encoding="utf-8")
    return out


if __name__ == "__main__":
    print("written", build())
