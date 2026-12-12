"""Writes live/apply_dual_to_live.py: ONE standalone patcher (no AgentGate needed) for the LIVE bot folder.
Run this generator only after changing lab/dual_edits.py.   python tools\\gen_live_patcher.py"""
import pprint
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lab.dual_edits import EDITS, NEW_FILES

TEMPLATE = r'''"""apply_dual_to_live.py  -  turns the LIVE gym bot into the gym + dental clinic bot.  Standalone, Python 3.8 or newer.

Run it INSIDE the folder that holds flask_app.py, brain.py, settings.py ... (on PythonAnywhere: ~/mysite).
    python apply_dual_to_live.py --check                     shows whether every edit fits, changes nothing
    python apply_dual_to_live.py --diff                      shows every changed piece, changes nothing
    python apply_dual_to_live.py --i-set-app-secret          applies it (backup first)
    python apply_dual_to_live.py --undo                      puts the old files back, removes routing.py
    --force   apply although routing.py already exists       --no-tests   skip the quick syntax check

READ THIS FIRST: after this patch the bot REFUSES every WhatsApp message while APP_SECRET is empty
(that is the fix for the open door). So APP_SECRET=... must be in secrets.env BEFORE you apply it,
and you need the flag --i-set-app-secret to prove you did that. Afterwards: Reload on the Web tab,
then send a real WhatsApp message. The dental clinic needs dental rows in the Slots tab of your sheet.
Undo = --undo, then Reload."""
import argparse
import difflib
import json
import os
import shutil
import sys
import time

COPY_FILES = ["flask_app.py", "config.py", "db.py", "wa.py", "brain.py", "handover.py", "settings.py", "sheet_tools.py"]
BACKUP_DIR = ".dual_backup"
MANIFEST = ".dual_manifest.json"

EDITS = __EDITS__

NEW_FILES = __NEW_FILES__


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def build(folder):
    texts, problems = {}, []
    for name in COPY_FILES:
        p = os.path.join(folder, name)
        if not os.path.exists(p):
            problems.append("missing file: " + name)
        else:
            texts[name] = read(p)
    if problems:
        return texts, problems
    for i, e in enumerate(EDITS, 1):
        want, got = e.get("count", 1), texts[e["file"]].count(e["old"])
        if got != want:
            problems.append("edit %d in %s: expected %d match, found %d. Starts with: %r" % (i, e["file"], want, got, e["old"][:60]))
        else:
            texts[e["file"]] = texts[e["file"]].replace(e["old"], e["new"])
    for name, text in NEW_FILES.items():
        texts[name] = text
    return texts, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--diff", action="store_true")
    ap.add_argument("--undo", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-tests", action="store_true")
    ap.add_argument("--i-set-app-secret", action="store_true")
    a = ap.parse_args()
    folder = os.path.abspath(a.dir)
    manifest = os.path.join(folder, MANIFEST)

    if a.undo:
        if not os.path.exists(manifest):
            sys.exit("nothing to undo: no " + MANIFEST + " here")
        m = json.load(open(manifest))
        for name in m["files"]:
            shutil.copy2(os.path.join(m["backup"], name), os.path.join(folder, name))
        for name in m["created"]:
            if os.path.exists(os.path.join(folder, name)):
                os.remove(os.path.join(folder, name))
        os.remove(manifest)
        print("undone: %d files restored, %d removed. Now click Reload on the Web tab." % (len(m["files"]), len(m["created"])))
        return

    texts, problems = build(folder)
    if problems:
        print("STOP. These files differ from the ones the patch was made for. Nothing was changed.")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    if a.diff:
        for name in COPY_FILES:
            for line in difflib.unified_diff(read(os.path.join(folder, name)).splitlines(), texts[name].splitlines(),
                                             "old/" + name, "new/" + name, lineterm="", n=1):
                print(line)
    print("%d edits fit. Folder: %s" % (len(EDITS), folder))
    if a.check or a.diff:
        print("check only: nothing changed. Reminder: put APP_SECRET in secrets.env before applying.")
        return
    if os.path.exists(manifest) and not a.force:
        sys.exit("A patch is already recorded here. Run --undo first, or use --force.")
    if os.path.exists(os.path.join(folder, "routing.py")) and not a.force:
        sys.exit("routing.py already exists. This folder looks patched. Use --force only if you are sure.")
    if not a.i_set_app_secret:
        sys.exit("STOP. Add APP_SECRET=... to secrets.env first, then run again with --i-set-app-secret. "
                 "Without a secret the patched bot refuses every WhatsApp message (that is the point of the fix).")
    if not a.no_tests:
        for name, text in texts.items():
            try:
                compile(text, name, "exec")
            except SyntaxError as e:
                sys.exit("STOP. The patched %s would not compile (%s). Nothing was changed." % (name, e))
    backup = os.path.join(folder, BACKUP_DIR, time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(backup)
    for name in COPY_FILES:
        shutil.copy2(os.path.join(folder, name), os.path.join(backup, name))
    for name, text in texts.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    json.dump({"backup": backup, "files": COPY_FILES, "created": list(NEW_FILES)}, open(manifest, "w"))
    print("done. Backup: " + backup)
    print("NEXT: 1) Web tab, click Reload.  2) Send a real WhatsApp message to the bot.  3) Add dental rows to the Slots tab.")
    print("      If anything is wrong: python apply_dual_to_live.py --undo, then Reload.")


if __name__ == "__main__":
    main()
'''


def render():
    return (TEMPLATE.replace("__EDITS__", pprint.pformat(EDITS, width=110, sort_dicts=False))
            .replace("__NEW_FILES__", pprint.pformat(NEW_FILES, width=110, sort_dicts=False)))


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "live" / "apply_dual_to_live.py"
    out.write_text(render(), encoding="utf-8")
    print("written", out)
