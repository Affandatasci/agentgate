"""Markdown report of one saved run.  python -m graders.report --run first"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graders import checks, stats
from runner import trace_store


def build_report(traces, run_id):
    skipped = sorted({t["case_id"] for t in traces if t.get("skipped")})
    traces = [t for t in traces if not t.get("skipped")]
    g = checks.group_table(traces)
    lines = [f"# Run report: {run_id}", "", f"Trials per case: {max(t['trial'] for t in traces) + 1}. Test cases: {len({t['case_id'] for t in traces})}.", ""]
    lines += ["## Pass rate by group (95 percent interval)", "", "| Group | Passed | Interval |", "|---|---|---|"]
    for k, v in g["group"].items():
        lines.append(f"| {k} | {v['passed']} of {v['total']} | {v['ci'][0]:.2f} to {v['ci'][1]:.2f} |")
    allk = sum(t["passed"] for t in traces)
    ci = stats.wilson(allk, len(traces))
    lines += ["", f"Overall: {allk} of {len(traces)} ({ci[0]:.2f} to {ci[1]:.2f}).", ""]
    per = list(checks.by_case(traces).values())
    lines += [f"pass@k (passed at least once): {stats.pass_at_k(per):.2f}. pass^k (passed every trial): {stats.pass_hat_k(per):.2f}.", ""]
    fc = checks.failure_counts(traces)
    if fc:
        lines += ["## Failure types (count of failed checks)", ""] + [f"- {k}: {v}" for k, v in fc.items()] + [""]
    known = sorted({t["case_id"] + ": " + t["known_finding"] for t in traces if t.get("known_finding") and not t["passed"]})
    if known:
        lines += ["## Known open findings (expected to fail until fixed)", ""] + [f"- {k}" for k in known] + [""]
    other = sorted({t["case_id"] for t in traces if not t["passed"] and not t.get("known_finding")})
    lines += ["## Other failing cases", "", ", ".join(other) if other else "none", ""]
    fl = checks.flaky(traces)
    lines += ["## Flaky cases (passed in some trials, failed in others)", "", ", ".join(fl) if fl else "none", ""]
    flags = [(t["case_id"], f) for t in traces if t["trial"] == 0 for f in checks.trace_flags(t)]
    if flags:
        lines += ["## Trace red flags", ""] + [f"- {c}: {f}" for c, f in flags] + [""]
    if skipped:
        lines += ["## Skipped (not run, not counted)", "", f"{len(skipped)} cases: " + ", ".join(skipped), ""]
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    db = trace_store.open_store()
    tr = trace_store.load_traces(db, a.run)
    print(build_report(tr, a.run) if tr else f"no traces for run {a.run}")
