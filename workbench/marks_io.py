"""Reads and writes YOUR hand marks (data/hand_marks.csv). No model ever writes this file."""
import csv
import config

FIELDS = ["case_id", "trial", "mark", "failure_tag", "note", "round"]


def load(path=None):
    path = path or config.MARKS_FILE
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_mark(case_id, trial, mark, failure_tag="", note="", round_no=1, path=None):
    path = path or config.MARKS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"case_id": case_id, "trial": trial, "mark": mark, "failure_tag": failure_tag, "note": note, "round": round_no})


def latest_marks(rows=None):
    """case_id -> 1 good or 0 bad (the newest mark wins)."""
    rows = load() if rows is None else rows
    out = {}
    for r in rows:
        out[r["case_id"]] = 1 if r["mark"] in ("1", "good", "pass") else 0
    return out


def tag_counts(rows=None):
    rows = load() if rows is None else rows
    c = {}
    for r in rows:
        if r["failure_tag"]:
            c[r["failure_tag"]] = c.get(r["failure_tag"], 0) + 1
    return dict(sorted(c.items(), key=lambda kv: -kv[1]))
