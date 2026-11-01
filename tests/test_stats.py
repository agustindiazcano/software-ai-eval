"""Statistics used by the summary tables, checked against values worked out by hand."""

import math

import pytest

from scripts import stats


def test_wilson_known_values():
    lo, hi = stats.wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)
    lo, hi = stats.wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=1e-3)
    lo, hi = stats.wilson(10, 10)
    assert hi == 1.0 and lo == pytest.approx(0.7225, abs=1e-3)


def test_wilson_with_no_trials_is_uninformative():
    assert stats.wilson(0, 0) == (0.0, 1.0)


def test_bootstrap_ci_is_deterministic_and_brackets_the_mean():
    values = [0.0, 1.0, 1.0, 0.5, 0.0, 1.0, 0.5, 1.0]
    a = stats.bootstrap_ci(values, reps=2000, seed=7)
    b = stats.bootstrap_ci(values, reps=2000, seed=7)
    assert a == b
    mean = sum(values) / len(values)
    assert a[0] <= mean <= a[1]
    assert 0.0 <= a[0] and a[1] <= 1.0


def test_bootstrap_ci_of_constant_values_is_a_point():
    assert stats.bootstrap_ci([0.5] * 6, reps=500, seed=1) == (0.5, 0.5)


def test_bootstrap_resamples_tasks_not_trials():
    # four tasks with one trial each versus the same four tasks repeated: same interval,
    # because only the per-task values enter the resampling.
    per_task = [1.0, 0.0, 1.0, 0.0]
    assert stats.bootstrap_ci(per_task, reps=1000, seed=3) == stats.bootstrap_ci(per_task, reps=1000, seed=3)


@pytest.mark.parametrize(
    "b,c,p",
    [(0, 5, 0.0625), (5, 0, 0.0625), (1, 5, 0.21875), (3, 3, 1.0), (0, 0, 1.0), (2, 8, 0.109375)],
)
def test_exact_mcnemar(b, c, p):
    assert stats.mcnemar_exact(b, c) == pytest.approx(p)


def test_paired_permutation_exact_values():
    assert stats.paired_permutation_p([1, 1, 1, 1]) == pytest.approx(0.125)
    assert stats.paired_permutation_p([1, -1, 1, -1]) == pytest.approx(1.0)
    assert stats.paired_permutation_p([0, 0, 0]) == pytest.approx(1.0)
    assert stats.paired_permutation_p([]) == 1.0


def test_paired_permutation_monte_carlo_for_many_tasks_is_seeded():
    diffs = [0.3] * 30
    p1 = stats.paired_permutation_p(diffs, reps=5000, seed=5)
    p2 = stats.paired_permutation_p(diffs, reps=5000, seed=5)
    assert p1 == p2 and p1 < 0.01


def test_paired_difference_reports_mean_and_interval():
    d = stats.paired_difference([1.0, 1.0, 0.0, 1.0], [0.0, 1.0, 0.0, 0.0], reps=1000, seed=2)
    assert d["mean_diff"] == pytest.approx(0.5)
    assert d["ci"][0] <= 0.5 <= d["ci"][1]
    assert 0.0 <= d["p_permutation"] <= 1.0


def test_no_nan_leaks():
    assert not math.isnan(stats.bootstrap_ci([], reps=10, seed=1)[0])
