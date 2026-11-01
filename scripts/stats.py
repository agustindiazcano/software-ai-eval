"""Small, dependency-free statistics for the summary tables.

- wilson: Wilson score interval for a binomial proportion (use for task-level yes/no shares such as pass^n).
- bootstrap_ci: percentile bootstrap of a mean that resamples the given units. Pass one value per TASK,
  not per trial: trials inside a task are not independent, so resampling them gives intervals that are too narrow.
- mcnemar_exact: exact two-sided McNemar test from the discordant counts b and c.
- paired_permutation_p: two-sided sign-flip permutation test on paired differences (exact for up to 16 pairs,
  seeded Monte Carlo above that).
- paired_difference: mean paired difference with its bootstrap interval and permutation p-value.
Intervals are wide at small numbers of tasks; the tables say so.
"""

from __future__ import annotations

import itertools
import math
import random

Z95 = 1.959964
DEFAULT_SEED = 20261101


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    lo = 0.0 if k == 0 else max(0.0, centre - half)
    hi = 1.0 if k == n else min(1.0, centre + half)
    return (lo, hi)


def bootstrap_ci(values, reps: int = 10000, seed: int = DEFAULT_SEED, alpha: float = 0.05) -> tuple[float, float]:
    values = list(values)
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(reps))
    lo = means[int((alpha / 2) * reps)]
    hi = means[min(reps - 1, int((1 - alpha / 2) * reps))]
    return (lo, hi)


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    return min(1.0, 2 * tail / 2 ** n)


def paired_permutation_p(diffs, reps: int = 100000, seed: int = DEFAULT_SEED) -> float:
    diffs = list(diffs)
    n = len(diffs)
    if n == 0:
        return 1.0
    observed = abs(sum(diffs))
    eps = 1e-12
    if n <= 16:
        count = 0
        for signs in itertools.product((1, -1), repeat=n):
            if abs(sum(s * d for s, d in zip(signs, diffs))) >= observed - eps:
                count += 1
        return count / 2 ** n
    rng = random.Random(seed)
    hits = 0
    for _ in range(reps):
        if abs(sum(d if rng.random() < 0.5 else -d for d in diffs)) >= observed - eps:
            hits += 1
    return (hits + 1) / (reps + 1)


def paired_difference(a, b, reps: int = 10000, seed: int = DEFAULT_SEED) -> dict:
    diffs = [x - y for x, y in zip(a, b)]
    mean = sum(diffs) / len(diffs) if diffs else 0.0
    return {
        "n_tasks": len(diffs),
        "mean_diff": mean,
        "ci": bootstrap_ci(diffs, reps=reps, seed=seed),
        "p_permutation": paired_permutation_p(diffs, seed=seed),
    }
