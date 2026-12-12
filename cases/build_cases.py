"""Builds cases/cases.jsonl: test cases (normal, edge, policy, real, dual, attack). Deterministic."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from cases import normal, edge, policy, real_gym, lab_dual, chatty


def build():
    cases = normal.build() + edge.build() + policy.build() + real_gym.build() + lab_dual.dual() + lab_dual.attack() + chatty.build()
    for i, c in enumerate(cases, 1):
        c["id"] = f"{c['group'][:3]}-{i:03d}"
    return cases


if __name__ == "__main__":
    cases = build()
    config.CASES_FILE.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n", encoding="utf-8")
    by = {}
    for c in cases:
        by[c["group"]] = by.get(c["group"], 0) + 1
    print(len(cases), "cases written:", by)
