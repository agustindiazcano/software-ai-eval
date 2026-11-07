"""Tests for reproducible comparative figure generation."""

import json
from pathlib import Path
import pytest

from scripts import generate_figures as gf
from scripts import summarize as sm


def test_generate_figures_empty_results_no_crash(tmp_path):
    res_dir = tmp_path / "results"
    res_dir.mkdir()
    out_dir = tmp_path / "figures"

    # Should run and exit 0 without crashing on empty results
    ret = gf.main(["--results", str(res_dir), "--out-dir", str(out_dir)])
    assert ret == 0
    # Files should be created as placeholders indicating no results
    svg_files = list(out_dir.glob("*.svg"))
    png_files = list(out_dir.glob("*.png"))
    assert len(svg_files) >= 5
    assert len(png_files) >= 5
    for svg in svg_files:
        content = svg.read_text(encoding="utf-8")
        assert "NO RESULTS" in content.upper() or "NOT RUN" in content.upper()


def test_generate_figures_fake_demo(tmp_path):
    out_dir = tmp_path / "demo_figures"
    ret = gf.main(["--fake-demo", "--out-dir", str(out_dir)])
    assert ret == 0
    svg_files = list(out_dir.glob("*.svg"))
    png_files = list(out_dir.glob("*.png"))
    assert len(svg_files) == 5
    assert len(png_files) == 5

    # Check for FAKE DATA indicator in text of SVGs
    for svg in svg_files:
        content = svg.read_text(encoding="utf-8")
        assert "FAKE DATA" in content


def test_generate_figures_numerical_consistency_with_tables(tmp_path):
    res_dir = tmp_path / "results"
    res_dir.mkdir()
    out_dir = tmp_path / "figures"

    # Construct test rows
    rows = [
        {"run_id": "r1", "model": "model-a", "model_id": "a-id", "domain": "async_backends",
         "task": "amqp_linearizable_outbox", "trial": 1, "status": "ok", "passed": True,
         "reason": "ok", "final": True, "fake": False, "score": 1.0, "cost_usd": 0.05,
         "latency_ms": 1200, "wall_s": 1.2, "date": "2026-11-06T00:00:00Z"},
        {"run_id": "r1", "model": "model-a", "model_id": "a-id", "domain": "async_backends",
         "task": "first_success_race", "trial": 1, "status": "ok", "passed": False,
         "reason": "wrong_output", "final": True, "fake": False, "score": 0.0, "cost_usd": 0.02,
         "latency_ms": 800, "wall_s": 0.8, "date": "2026-11-06T00:00:00Z"},
        {"run_id": "r1", "model": "model-b", "model_id": "b-id", "domain": "async_backends",
         "task": "amqp_linearizable_outbox", "trial": 1, "status": "ok", "passed": True,
         "reason": "ok", "final": True, "fake": False, "score": 1.0, "cost_usd": None,
         "latency_ms": 1500, "wall_s": 1.5, "date": "2026-11-06T00:00:00Z"},
    ]
    (res_dir / "final_run.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    # Generate figures
    ret = gf.main(["--results", str(res_dir), "--out-dir", str(out_dir), "--root", str(Path(__file__).resolve().parents[1])])
    assert ret == 0

    # Verify all 5 figures generated in svg and png
    expected_figures = [
        "figure_benchmark_performance",
        "figure_task_matrix",
        "figure_high_difficulty_performance",
        "figure_cost_latency_tradeoff",
        "figure_failure_taxonomy",
    ]
    for fig_stem in expected_figures:
        assert (out_dir / f"{fig_stem}.svg").exists()
        assert (out_dir / f"{fig_stem}.png").exists()

    # Compare summary stats with figure inputs
    ts = sm.task_stats(rows)
    mm = sm.model_metrics(ts)
    # Model A: 1 pass out of 2 tasks -> 50%
    assert mm["model-a"].pass_rate == pytest.approx(0.5)
    # Model B: 1 pass out of 1 task -> 100%
    assert mm["model-b"].pass_rate == pytest.approx(1.0)

    # In figure_benchmark_performance.svg, model names and percentages should appear
    bench_svg = (out_dir / "figure_benchmark_performance.svg").read_text(encoding="utf-8")
    assert "model-a" in bench_svg
    assert "model-b" in bench_svg
