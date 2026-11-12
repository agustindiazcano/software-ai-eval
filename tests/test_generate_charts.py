"""Tests for scripts/generate_charts.py: well-formed SVG, one colour per family, totals match the rows."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts import generate_charts as gc


def make_root(tmp_path: Path) -> Path:
    (tmp_path / "results").mkdir()
    (tmp_path / "tasks" / "async_backends" / "t1").mkdir(parents=True)
    (tmp_path / "tasks" / "async_backends" / "t1" / "metadata.json").write_text(json.dumps({"reviewed_by_owner": True}))
    rows = []
    for model, model_id, passed, cost in (("anthropic-claude-sonnet-5-5-medium", "claude-sonnet-5-5", True, 0.5),
                                          ("openai-gpt-6-1-sol-medium", "gpt-6.1-sol", False, 0.25)):
        for trial in (1, 2):
            rows.append({"run_id": "r", "model": model, "model_id": model_id, "domain": "async_backends", "task": "t1",
                         "trial": trial, "status": "ok", "passed": passed, "reason": "ok" if passed else "wrong_output",
                         "score": 1.0 if passed else 0.0, "cost_usd": cost, "wall_s": 10.0, "latency_ms": 10000,
                         "input_tokens": 1000, "output_tokens": 2000, "reasoning_tokens": 500,
                         "settings": {"effort": "medium", "max_output_tokens": 65536}, "transcript": f"{model}/a/t1/trial_{trial}.txt",
                         "date": "2026-11-08T00:00:00+00:00", "final": True, "fake": False})
    (tmp_path / "results" / "r.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return tmp_path


def test_charts_are_well_formed_and_use_one_colour_per_family(tmp_path):
    assert len(gc.ORDER) == 17
    expected_order = [
        "hero.svg",
        "scorecard.svg",
        "pareto_frontier.svg",
        "reliability_gap.svg",
        "leaderboard.svg",
        "domain_scores.svg",
        "domain_and_difficulty.svg",
        "cost.svg",
        "cost_per_trial.svg",
        "cost_by_family.svg",
        "tokens.svg",
        "time.svg",
        "compute_scaling.svg",
        "task_difficulty.svg",
        "failure_taxonomy.svg",
        "failure_taxonomy_and_funnel.svg",
        "heatmap.svg",
    ]
    assert gc.ORDER == expected_order
    files = gc.build(make_root(tmp_path))
    assert set(files) == set(gc.ORDER) | set(gc.APPENDIX) | {n.replace(".svg", "_h.svg") for n in gc.HORIZONTAL}
    for name, svg in files.items():
        ET.fromstring(svg)
    pareto = files["pareto_frontier.svg"]
    assert gc.FAMILIES["Anthropic"][0] in pareto and gc.FAMILIES["OpenAI"][0] in pareto
    assert gc.AUTHOR in pareto and gc.AFFILIATION in pareto


def test_total_cost_is_the_sum_of_the_rows(tmp_path):
    files = gc.build(make_root(tmp_path))
    assert "$1.50" in files["hero.svg"]
    assert "$1.50" in files["scorecard.svg"]


def test_page_and_readme_block(tmp_path):
    root = make_root(tmp_path)
    files = gc.build(root)
    assert "<svg" in gc.page(files) and gc.AUTHOR in gc.page(files)
    readme = tmp_path / "README.md"
    readme.write_text("a\n<!-- CHARTS:START -->\nold\n<!-- CHARTS:END -->\nb\n")
    gc.update_readme(readme, gc.readme_block(files, 0.0, "docs/charts"))
    text = readme.read_text()
    assert "old" not in text and "docs/charts/png/hero.png" in text and text.startswith("a\n") and text.rstrip().endswith("b")


def test_scorecard_lists_every_model_with_traffic_lights(tmp_path):
    files = gc.build(make_root(tmp_path))
    card = files["scorecard.svg"]
    assert "Claude Sonnet 5.5" in card and "GPT-6.1 Sol" in card
    assert gc.GREEN in card and gc.RED in card
    assert "PASSES / $1" in card


def test_pareto_and_reliability_gap_contracts(tmp_path):
    files = gc.build(make_root(tmp_path))
    pareto = files["pareto_frontier.svg"]
    assert "Pareto" in pareto
    rel = files["reliability_gap.svg"]
    assert "binomial" in rel.lower() or "(pass@1)" in rel


def test_every_family_has_a_logo_in_icons():
    from scripts.chart_icons import ICONS
    assert set(ICONS) == set(gc.FAMILIES) - {"Other"}


def test_html_title_and_heading_name_the_four_areas(tmp_path):
    files = gc.build(make_root(tmp_path))
    page = gc.page(files)
    assert f"<title>{gc.TITLE}: {gc.SUBJECT}</title>" in page.replace("&amp;", "&")
    assert "<h1>AI Eval: Software</h1>" in page and f"<p>{gc.SUBJECT}</p>" in page
    assert gc.SUBJECT in files["hero.svg"]


def test_gemini_and_gemma_share_the_google_logo():
    from scripts.chart_icons import ICONS
    assert ICONS["Google Gemini"] == ICONS["Google Gemma"]


def test_light_theme_differs_from_dark_and_is_well_formed(tmp_path):
    root = make_root(tmp_path)
    dark = gc.build(root, "dark")
    light = gc.build(root, "light")
    gc.set_theme("dark")
    assert dark["pareto_frontier.svg"] != light["pareto_frontier.svg"]
    assert gc.THEMES["light"]["BG"] in light["pareto_frontier.svg"] and gc.THEMES["dark"]["BG"] in dark["pareto_frontier.svg"]
    for svg in light.values():
        ET.fromstring(svg)
    page = gc.page(dark, light)
    assert 'id="t"' in page and 'class="light"' in page
    block = gc.readme_block(dark, 0.0, "docs/charts")
    assert "prefers-color-scheme: dark" in block and "docs/charts/png/light/hero.png" in block


def test_appendix_keeps_the_earlier_charts_after_the_main_ones(tmp_path):
    assert gc.APPENDIX == ["score_vs_cost.svg", "effort_ablation.svg", "heatmap_scores.svg", "mutation_tasks.svg",
                           "heatmap_pass_fail.svg", "consistency_across_trials.svg"]
    assert not set(gc.APPENDIX) & set(gc.ORDER)
    files = gc.build(make_root(tmp_path), "dark")
    html = gc.page(files, files)
    assert html.count('class="card"') == len(gc.ORDER) + len(gc.APPENDIX)
    assert html.index("Appendix: earlier charts") < html.index("Score against cost")


def test_bar_charts_have_horizontal_ranking_variants_and_a_toggle(tmp_path):
    files = gc.build(make_root(tmp_path), "dark")
    assert sorted(gc.HORIZONTAL) == ["cost.svg", "cost_per_trial.svg", "leaderboard.svg", "time.svg", "tokens.svg"]
    for name in gc.HORIZONTAL:
        h = files[name.replace(".svg", "_h.svg")]
        ET.fromstring(h)
        assert h != files[name]
    html = gc.page(files, files)
    assert html.count('class="orient"') == len(gc.HORIZONTAL)
    assert html.count('class="card"') == len(gc.ORDER) + len(gc.APPENDIX)
