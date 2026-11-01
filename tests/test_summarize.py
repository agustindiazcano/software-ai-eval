import json

import pytest

from scripts import summarize_results as sr


def row(model, domain, task, trial, passed, cost=0.01, wall=1.0, status="ok", score=None):
    return {
        "model": model, "domain": domain, "task": task, "trial": trial, "passed": passed,
        "score": (1.0 if passed else 0.0) if score is None else score,
        "cost_usd": cost, "wall_s": wall, "status": status,
        "reason": "ok" if passed else "wrong_output",
    }


ROWS = [
    # model A, task t1 (domain d1): passes 2 of 3
    row("A", "d1", "t1", 1, True), row("A", "d1", "t1", 2, True), row("A", "d1", "t1", 3, False),
    # model A, task t2 (domain d1): passes 3 of 3
    row("A", "d1", "t2", 1, True), row("A", "d1", "t2", 2, True), row("A", "d1", "t2", 3, True),
    # model A, task t3 (domain d2): passes 0 of 3
    row("A", "d2", "t3", 1, False), row("A", "d2", "t3", 2, False), row("A", "d2", "t3", 3, False),
    # provider error: excluded from rates and counted
    row("A", "d2", "t3", 4, False, status="provider_error"),
]


def test_per_task_metrics():
    stats = sr.per_task(ROWS)
    t1 = stats[("A", "d1", "t1")]
    assert t1.n == 3 and t1.passes == 2
    assert t1.pass_rate == pytest.approx(2 / 3)
    assert t1.pass_at_k == 1.0 and t1.pass_pow_k == 0.0
    assert stats[("A", "d1", "t2")].pass_pow_k == 1.0
    t3 = stats[("A", "d2", "t3")]
    assert t3.pass_at_k == 0.0 and t3.errors == 1 and t3.n == 3


def test_per_domain_and_overall_are_means_over_tasks():
    d = sr.per_group(sr.per_task(ROWS), by="domain")
    assert d[("A", "d1")].pass_rate == pytest.approx((2 / 3 + 1) / 2)
    assert d[("A", "d2")].pass_rate == 0.0
    overall = sr.per_group(sr.per_task(ROWS), by="overall")[("A",)]
    assert overall.pass_rate == pytest.approx((2 / 3 + 1 + 0) / 3)
    assert overall.pass_at_k == pytest.approx(2 / 3)
    assert overall.pass_pow_k == pytest.approx(1 / 3)


def test_spread_is_the_range_of_per_trial_pass_rates():
    overall = sr.per_group(sr.per_task(ROWS), by="overall")[("A",)]
    # trial 1: t1 pass, t2 pass, t3 fail = 2/3 ; trial 3: t1 fail, t2 pass, t3 fail = 1/3
    assert overall.spread_min == pytest.approx(1 / 3)
    assert overall.spread_max == pytest.approx(2 / 3)


def test_cost_and_runtime_are_summed_and_null_cost_is_kept_null():
    t1 = sr.per_task(ROWS)[("A", "d1", "t1")]
    assert t1.cost_usd == pytest.approx(0.03) and t1.wall_s == pytest.approx(3.0)
    rows = [row("B", "d", "t", 1, True, cost=None), row("B", "d", "t", 2, True, cost=None)]
    assert sr.per_task(rows)[("B", "d", "t")].cost_usd is None


def test_markdown_has_three_tables_never_only_overall():
    md = sr.to_markdown(ROWS)
    assert "## Per task" in md and "## Per domain" in md and "## Overall" in md
    assert "pass^k" in md and "pass@k" in md and "d1" in md and "t2" in md


def test_load_rows_ignores_probe_files(tmp_path):
    (tmp_path / "run1.jsonl").write_text(json.dumps(ROWS[0]) + "\n")
    (tmp_path / "probe_run1.jsonl").write_text(json.dumps(ROWS[1]) + "\n")
    assert len(sr.load_rows(tmp_path)) == 1


def test_main_writes_markdown_file(tmp_path):
    (tmp_path / "run1.jsonl").write_text("\n".join(json.dumps(r) for r in ROWS) + "\n")
    out = tmp_path / "summary.md"
    assert sr.main(["--results", str(tmp_path), "--out", str(out)]) == 0
    assert "## Overall" in out.read_text()
