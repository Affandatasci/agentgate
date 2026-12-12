"""How good is the judge? Compare it with YOUR hand marks. Pure functions, no network.
Marks: a case is good (1) or bad (0) for one criterion or overall."""
import hashlib
import random
from graders import stats


def split(case_ids):
    """Deterministic 50/50 split into dev (tune the judge prompt on these) and test (touch once)."""
    dev, test = [], []
    for c in sorted(case_ids):
        (dev if int(hashlib.sha256(c.encode()).hexdigest(), 16) % 2 == 0 else test).append(c)
    return dev, test


def confusion(marks, judge):
    """marks, judge: dict case_id -> 1 (good) or 0 (bad). Positive = good."""
    tp = fp = fn = tn = 0
    for c in marks.keys() & judge.keys():
        m, j = marks[c], judge[c]
        tp += m == 1 and j == 1
        fp += m == 0 and j == 1
        fn += m == 1 and j == 0
        tn += m == 0 and j == 0
    return tp, fp, fn, tn


def rates(tp, fp, fn, tn):
    tpr = tp / (tp + fn) if tp + fn else 0.0
    tnr = tn / (tn + fp) if tn + fp else 0.0
    return tpr, tnr


def corrected_pass_rate(observed, tpr, tnr):
    """Fix the judge's bias: (observed + TNR - 1) / (TPR + TNR - 1). None if the judge is no better than a coin."""
    den = tpr + tnr - 1
    if den <= 0:
        return None
    return min(1.0, max(0.0, (observed + tnr - 1) / den))


def bootstrap_ci(marks, judge, reps=1000, seed=1):
    ids = sorted(marks.keys() & judge.keys())
    rng = random.Random(seed)
    tprs, tnrs = [], []
    for _ in range(reps):
        sample = [ids[rng.randrange(len(ids))] for _ in ids]
        tp = fp = fn = tn = 0
        for c in sample:
            m, j = marks[c], judge[c]
            tp += m == 1 and j == 1
            fp += m == 0 and j == 1
            fn += m == 1 and j == 0
            tn += m == 0 and j == 0
        t1, t2 = rates(tp, fp, fn, tn)
        tprs.append(t1)
        tnrs.append(t2)
    tprs.sort(); tnrs.sort()
    q = lambda xs: (xs[int(0.025 * reps)], xs[int(0.975 * reps) - 1])
    return {"tpr_ci": q(tprs), "tnr_ci": q(tnrs)}


def report(marks, judge):
    tp, fp, fn, tn = confusion(marks, judge)
    tpr, tnr = rates(tp, fp, fn, tn)
    n = tp + fp + fn + tn
    observed = (tp + fp) / n if n else 0.0
    return {"n": n, "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn}, "tpr": tpr, "tnr": tnr,
            "kappa": stats.cohen_kappa(tp, fp, fn, tn), "observed_pass": observed,
            "corrected_pass": corrected_pass_rate(observed, tpr, tnr), **bootstrap_ci(marks, judge)}
