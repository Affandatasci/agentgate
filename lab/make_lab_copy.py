"""Builds the gym + dental LAB copy of your bot from your whatsapp_bot folder. Your live files are never changed.
  python lab\\make_lab_copy.py --check        shows what it would do
  python lab\\make_lab_copy.py                builds ..\\whatsapp_bot_lab
  python lab\\make_lab_copy.py --diff         shows every changed piece
  python lab\\make_lab_copy.py --force        rebuilds an existing lab folder"""
import argparse
import difflib
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from lab.dual_edits import EDITS, NEW_FILES

COPY_FILES = ["flask_app.py", "config.py", "db.py", "wa.py", "brain.py", "handover.py", "settings.py", "sheet_tools.py"]


def apply_edits(src, edits=EDITS, new_files=NEW_FILES):
    """src: folder with the bot files. Returns ({file: new_text}, [problems]). Changes nothing on disk."""
    texts, problems = {}, []
    for f in COPY_FILES:
        p = Path(src) / f
        if not p.exists():
            problems.append(f"missing file: {f}")
        else:
            texts[f] = p.read_text(encoding="utf-8")
    if problems:
        return texts, problems
    for i, e in enumerate(edits, 1):
        t = texts[e["file"]]
        want = e.get("count", 1)
        got = t.count(e["old"])
        if got != want:
            problems.append(f"edit {i} in {e['file']}: expected {want} match, found {got}. First words: {e['old'][:60]!r}")
            continue
        texts[e["file"]] = t.replace(e["old"], e["new"])
    for name, text in new_files.items():
        texts[name] = text
    return texts, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(config.BOT_DIR))
    ap.add_argument("--dest", default=str(config.REPO_ROOT / "whatsapp_bot_lab"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--diff", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    texts, problems = apply_edits(a.src)
    if problems:
        print("STOP. Your bot files differ from the ones I read. Nothing was written.")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    if a.diff:
        for f in COPY_FILES:
            old = (Path(a.src) / f).read_text(encoding="utf-8").splitlines()
            for line in difflib.unified_diff(old, texts[f].splitlines(), f"live/{f}", f"lab/{f}", lineterm="", n=1):
                print(line)
    print(f"{len(EDITS)} edits fit your files. Lab folder: {a.dest}")
    if a.check or a.diff:
        print("check only: nothing written.")
        return
    dest = Path(a.dest)
    if dest.exists() and not a.force:
        sys.exit("The lab folder already exists. Use --force to rebuild it.")
    dest.mkdir(parents=True, exist_ok=True)
    for f, t in texts.items():
        (dest / f).write_text(t, encoding="utf-8")
    print(f"written {len(texts)} files. Your live whatsapp_bot folder was not touched.")


if __name__ == "__main__":
    main()
