"""Release gate. Exit code 0 = ship, 1 = blocked.   python -m gate.gate --a base --b change"""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graders import compare as cmp
from runner import trace_store

THRESHOLDS = Path(__file__).with_name("thresholds.json")


def decide(traces_a, traces_b, th=None):
    th = th or json.loads(THRESHOLDS.read_text())
    ig = lambda ts: [t for t in ts if not t.get("known_finding") and not t.get("skipped")]
    a, b = ig(traces_a), ig(traces_b)
    new_skips = sorted({t["case_id"] for t in traces_b if t.get("skipped")} - {t["case_id"] for t in traces_a if t.get("skipped")})
    r = cmp.compare(a, b)
    reasons = []
    if -r["diff"] > th["max_pass_rate_drop"] and r["p_value"] < th["alpha"]:
        reasons.append(f"pass rate dropped by {-r['diff']:.3f} and the test says it is not noise (p={r['p_value']:.3f})")
    if new_skips:
        reasons.append(f"{len(new_skips)} cases were skipped in B but ran in A (bot files missing?). A gate cannot ship what it did not test.")
    group_of = {t["case_id"]: t["group"] for t in b}
    hard = [c for c in r["regressions"] if group_of.get(c) in th["hard_groups"]]
    if hard:
        reasons.append("a policy case that used to pass now fails: " + ", ".join(hard))
    return {"ship": not reasons, "reasons": reasons, "compare": r}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    x = ap.parse_args()
    db = trace_store.open_store()
    out = decide(trace_store.load_traces(db, x.a), trace_store.load_traces(db, x.b))
    print(cmp.format_result(out["compare"]))
    print("GATE:", "SHIP" if out["ship"] else "BLOCKED")
    for why in out["reasons"]:
        print(" -", why)
    sys.exit(0 if out["ship"] else 1)
