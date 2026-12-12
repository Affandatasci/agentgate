"""Reads a public support-dialogue file YOU downloaded yourself (CSV with columns text,intent)
and turns a sample into cases. Nothing is downloaded here. Check the data licence first.
Run:  python -m cases.public_import path\\to\\file.csv 50"""
import csv
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config


def load_cases(csv_path, limit=50):
    cases = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            if len(cases) >= limit:
                break
            if row.get("text"):
                cases.append(dict(id=f"pub-{i:04d}", group="public", intent=row.get("intent", "unknown"),
                                  difficulty="real", persona="real", channel="whatsapp", customer_id="c001",
                                  setup=[], messages=[row["text"]], checks={}))
    return cases


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python -m cases.public_import file.csv [limit]")
    cs = load_cases(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 50)
    out = config.ROOT / "cases" / "public_cases.jsonl"
    out.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cs) + "\n", encoding="utf-8")
    print(len(cs), "cases written to", out)
