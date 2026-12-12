"""Statistics with the standard library only. Every function is small and tested."""
import math
import random


def wilson(k, n, z=1.96):
    """95 percent interval for a pass rate of k out of n."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar_exact(b, c):
    """Two-sided exact p value. b = cases only A passed, c = cases only B passed."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def paired_bootstrap(a, b, reps=2000, seed=1):
    """a, b = lists of 0/1 outcomes for the same cases. Returns (mean B minus A, low, high)."""
    rng = random.Random(seed)
    n = len(a)
    diffs = [y - x for x, y in zip(a, b)]
    stats = []
    for _ in range(reps):
        s = sum(diffs[rng.randrange(n)] for _ in range(n)) / n
        stats.append(s)
    stats.sort()
    return (sum(diffs) / n, stats[int(0.025 * reps)], stats[int(0.975 * reps) - 1])


def pass_hat_k(per_case_trials):
    """pass^k: share of cases that passed in ALL their trials. Input: list of lists of 0/1."""
    if not per_case_trials:
        return 0.0
    return sum(1 for t in per_case_trials if all(t)) / len(per_case_trials)


def pass_at_k(per_case_trials):
    """pass@k: share of cases that passed in AT LEAST ONE trial."""
    if not per_case_trials:
        return 0.0
    return sum(1 for t in per_case_trials if any(t)) / len(per_case_trials)


def min_detectable_change(n_cases, discordant_rate=0.1):
    """Rough smallest change in pass rate a run of n_cases can show (about 80 percent power).
    discordant_rate = share of cases expected to flip between the two versions. An estimate, not a promise."""
    if n_cases == 0:
        return 1.0
    return 2.8 * math.sqrt(discordant_rate / n_cases)


def cohen_kappa(tp, fp, fn, tn):
    n = tp + fp + fn + tn
    if n == 0:
        return 0.0
    po = (tp + tn) / n
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)
