"""Summary tables, built from hand-made rows. No results exist; everything here is fake data."""

import json

import pytest

from scripts import summarize as sm


def row(model, task, trial, passed, domain="d1", reason=None, status="ok", effort=None, model_id=None,
        cost=0.01, wall=1.0, score=None, run_id="r1"):
    reason = reason or ("ok" if passed else "wrong_output")
    return {
        "run_id": run_id, "model": model, "model_id": model_id or model + "-id", "domain": domain, "task": task,
        "trial": trial, "status": status, "passed": passed, "reason": reason,
        "score": (1.0 if passed else 0.0) if score is None else score,
        "cost_usd": cost, "wall_s": wall, "settings": {"effort": effort},
        "transcript": f"{model}/{domain}/{task}/trial_{trial}.txt", "date": "2026-11-01T00:00:00+00:00",
        "input_tokens": 10, "output_tokens": 20,
    }


A = [  # model A: t1 2/3, t2 3/3, t3 0/3
    row("A", "t1", 1, True), row("A", "t1", 2, True), row("A", "t1", 3, False),
    row("A", "t2", 1, True), row("A", "t2", 2, True), row("A", "t2", 3, True),
    row("A", "t3", 1, False, domain="d2"), row("A", "t3", 2, False, domain="d2"), row("A", "t3", 3, False, domain="d2"),
]
B = [  # model B: t1 3/3, t2 0/3, t3 3/3
    *[row("B", "t1", i, True) for i in (1, 2, 3)],
    *[row("B", "t2", i, False) for i in (1, 2, 3)],
    *[row("B", "t3", i, True, domain="d2") for i in (1, 2, 3)],
]


def test_task_stats_and_equal_weight_pass_rate():
    ts = sm.task_stats(A)
    assert ts[("A", "d1", "t1")].passes == 2 and ts[("A", "d1", "t1")].n == 3
    m = sm.model_metrics(ts)["A"]
    assert m.pass_rate == pytest.approx((2 / 3 + 1 + 0) / 3)
    assert m.pass_at_n == pytest.approx(2 / 3)
    assert m.pass_pow_n == pytest.approx(1 / 3)
    assert m.n_tasks == 3


def test_tasks_with_different_trial_counts_keep_equal_weight():
    rows = [row("A", "t1", 1, True), row("A", "t2", 1, False), row("A", "t2", 2, True), row("A", "t2", 3, True),
            row("A", "t2", 4, False)]
    m = sm.model_metrics(sm.task_stats(rows))["A"]
    assert m.pass_rate == pytest.approx((1.0 + 0.5) / 2)


def test_infra_errors_are_excluded_from_the_denominator_and_listed():
    rows = A + [row("A", "t1", 4, False, status="infra_error", reason="runtime_error")]
    ts = sm.task_stats(rows)
    assert ts[("A", "d1", "t1")].n == 3 and ts[("A", "d1", "t1")].infra == 1
    md = sm.build_summary(rows)
    assert "infra_error" in md


def test_truncated_counts_as_failure_and_is_reported_separately():
    rows = [row("A", "t1", 1, True), row("A", "t1", 2, False, reason="truncated"), row("A", "t1", 3, True)]
    ts = sm.task_stats(rows)[("A", "d1", "t1")]
    assert ts.n == 3 and ts.passes == 2 and ts.truncated == 1
    md = sm.build_summary(rows)
    assert "Truncated trials" in md
    assert "t1" in md.split("Truncated trials")[-1]


def test_n_equals_one_is_supported():
    m = sm.model_metrics(sm.task_stats([row("A", "t1", 1, True), row("A", "t2", 1, False)]))["A"]
    assert m.pass_rate == 0.5 and m.pass_at_n == 0.5 and m.pass_pow_n == 0.5


def test_latest_run_per_model_and_task_wins():
    old = [row("A", "t1", i, False, run_id="r1") for i in (1, 2, 3)]
    new = [row("A", "t1", i, True, run_id="r2") for i in (1, 2, 3)]
    for r in new:
        r["date"] = "2026-11-02T00:00:00+00:00"
    ts = sm.task_stats(sm.latest_runs(old + new))
    assert ts[("A", "d1", "t1")].passes == 3


def test_summary_has_all_tables_and_computed_numbers_only():
    md = sm.build_summary(A + B)
    for header in ("## T1", "## T2", "## T3", "## T4", "## T5", "## T6"):
        assert header in md
    assert "2/3" in md and "3/3" in md and "0/3" in md
    assert "[" in md  # interval brackets
    assert "pass^n" in md and "pass@n" in md


def test_t2_orders_tasks_by_prerun_ranking_and_marks_the_control(tmp_path):
    for name, total, control in (("t1", 2, False), ("t2", 5, False), ("t3", 3, True)):
        d = tmp_path / "tasks" / ("d2" if name == "t3" else "d1") / name
        d.mkdir(parents=True)
        (d / "metadata.json").write_text(json.dumps({"prerun_score": {"total": total}, "control": control}))
    md = sm.build_summary(A + B, root=tmp_path)
    t2 = md.split("## T2")[1].split("## T3")[0]
    assert t2.index("t2") < t2.index("t3") < t2.index("t1")
    assert "control" in t2


def test_t3_domain_table():
    t3 = sm.build_summary(A + B).split("## T3")[1].split("## T4")[0]
    assert "d1" in t3 and "d2" in t3


def test_t4_failure_taxonomy_counts_reason_codes():
    rows = A + [row("A", "t2", 4, False, reason="timeout"), row("A", "t2", 5, False, reason="no_code_block")]
    t4 = sm.build_summary(rows).split("## T4")[1].split("## T5")[0]
    assert "wrong_output" in t4 and "timeout" in t4 and "no_code_block" in t4


def test_t5_reasoning_effort_check_flags_a_regression():
    low = [row("S-low", "t1", i, True, effort="low", model_id="same-id") for i in (1, 2, 3)]
    high = [row("S-high", "t1", i, False, effort="high", model_id="same-id") for i in (1, 2, 3)]
    t5 = sm.build_summary(low + high).split("## T5")[1].split("## T6")[0]
    assert "same-id" in t5 and "low" in t5 and "high" in t5
    assert "higher effort scored lower" in t5.lower()


def test_t6_skeleton_names_failing_models_and_the_first_failing_transcript():
    t6 = sm.build_summary(A + B).split("## T6")[1]
    assert "A/d1/t1/trial_3.txt" in t6
    assert "B/d1/t2/trial_1.txt" in t6
    assert "TODO(owner)" in t6


def test_paired_comparison_between_two_models():
    md = sm.build_summary(A + B)
    assert "McNemar" in md and "permutation" in md.lower()


def test_fake_demo_is_labelled_and_never_written_under_results(tmp_path):
    md = sm.fake_demo()
    assert "FAKE DATA" in md.splitlines()[0]
    assert sm.main(["--fake-demo", "--out", str(tmp_path / "results" / "SUMMARY.md")]) == 2
    assert not (tmp_path / "results" / "SUMMARY.md").exists()
    assert sm.main(["--fake-demo", "--out", str(tmp_path / "demo.md")]) == 0
    assert "FAKE DATA" in (tmp_path / "demo.md").read_text()


def test_load_rows_reads_only_top_level_result_files(tmp_path):
    (tmp_path / "pilot").mkdir()
    (tmp_path / "regrade").mkdir()
    (tmp_path / "run1.jsonl").write_text(json.dumps(A[0]) + "\n")
    (tmp_path / "probe_run1.jsonl").write_text(json.dumps(A[1]) + "\n")
    (tmp_path / "pilot" / "p.jsonl").write_text(json.dumps(A[2]) + "\n")
    (tmp_path / "regrade" / "g.jsonl").write_text(json.dumps(A[3]) + "\n")
    assert len(sm.load_rows(tmp_path)) == 1


def test_readme_block_is_replaced_idempotently(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("intro\n<!-- TABLES:START -->\nold\n<!-- TABLES:END -->\noutro\n")
    (tmp_path / "res").mkdir()
    (tmp_path / "res" / "r.jsonl").write_text("\n".join(json.dumps(r) for r in A + B) + "\n")
    for _ in range(2):
        assert sm.main(["--results", str(tmp_path / "res"), "--readme", str(readme), "--out", str(tmp_path / "S.md")]) == 0
    text = readme.read_text()
    assert text.startswith("intro\n") and text.endswith("outro\n") and "old" not in text
    assert text.count("<!-- TABLES:START -->") == 1 and "T1" in text


def test_readme_block_says_no_results_when_empty(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("<!-- TABLES:START -->\nold\n<!-- TABLES:END -->\n")
    (tmp_path / "res").mkdir()
    sm.main(["--results", str(tmp_path / "res"), "--readme", str(readme), "--out", str(tmp_path / "S.md")])
    assert "No results yet" in readme.read_text()
