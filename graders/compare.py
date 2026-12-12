"""Compare two saved runs: is B better, worse, or just noise?
python -m graders.compare --a base --b change"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graders import checks, stats
from runner import trace_store


def compare(traces_a, traces_b, rule="majority"):
    pa, pb = checks.case_pass(traces_a, rule), checks.case_pass(traces_b, rule)
    ids = sorted(set(pa) & set(pb))
    a = [pa[i] for i in ids]
    b = [pb[i] for i in ids]
    only_a = [i for i in ids if pa[i] and not pb[i]]    # regressions
    only_b = [i for i in ids if pb[i] and not pa[i]]    # fixes
    diff, lo, hi = stats.paired_bootstrap(a, b) if ids else (0.0, 0.0, 0.0)
    return {"n_cases": len(ids), "rate_a": sum(a) / len(a) if a else 0, "rate_b": sum(b) / len(b) if b else 0,
            "diff": diff, "diff_low": lo, "diff_high": hi, "regressions": only_a, "fixes": only_b,
            "p_value": stats.mcnemar_exact(len(only_a), len(only_b)),
            "min_detectable": stats.min_detectable_change(len(ids)),
            "verdict": verdict(len(only_a), len(only_b))}


def verdict(regress, fixes, alpha=0.05):
    p = stats.mcnemar_exact(regress, fixes)
    if p < alpha and regress > fixes:
        return "WORSE (not noise)"
    if p < alpha and fixes > regress:
        return "BETTER (not noise)"
    return "no clear difference (could be noise)"


def format_result(r):
    return "\n".join([
        f"cases compared: {r['n_cases']}",
        f"pass rate A: {r['rate_a']:.3f}   B: {r['rate_b']:.3f}   change: {r['diff']:+.3f} ({r['diff_low']:+.3f} to {r['diff_high']:+.3f})",
        f"cases that got worse: {len(r['regressions'])} {r['regressions']}",
        f"cases that got better: {len(r['fixes'])} {r['fixes']}",
        f"exact test p value: {r['p_value']:.3f}",
        f"smallest change this run size can show (rough): {r['min_detectable']:.3f}",
        f"verdict: {r['verdict']}"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--rule", default="majority", choices=["majority", "all"])
    x = ap.parse_args()
    db = trace_store.open_store()
    print(format_result(compare(trace_store.load_traces(db, x.a), trace_store.load_traces(db, x.b), x.rule)))
