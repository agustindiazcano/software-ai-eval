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
    files = gc.build(make_root(tmp_path))
    assert set(files) == set(gc.ORDER)
    for name, svg in files.items():
        ET.fromstring(svg)
    board = files["leaderboard.svg"]
    assert gc.FAMILIES["Anthropic"][0] in board and gc.FAMILIES["OpenAI"][0] in board
    assert gc.AUTHOR in board and gc.AFFILIATION in board


def test_total_cost_is_the_sum_of_the_rows(tmp_path):
    files = gc.build(make_root(tmp_path))
    assert "$1.50" in files["hero.svg"]
    assert "$1.50" in files["cost_by_family.svg"]


def test_page_and_readme_block(tmp_path):
    root = make_root(tmp_path)
    files = gc.build(root)
    assert "<svg" in gc.page(files) and gc.AUTHOR in gc.page(files)
    readme = tmp_path / "README.md"
    readme.write_text("a\n<!-- CHARTS:START -->\nold\n<!-- CHARTS:END -->\nb\n")
    gc.update_readme(readme, gc.readme_block(files, 0.0, "docs/charts"))
    text = readme.read_text()
    assert "old" not in text and "docs/charts/hero.svg" in text and text.startswith("a\n") and text.rstrip().endswith("b")


def test_scorecard_lists_every_model_with_traffic_lights(tmp_path):
    files = gc.build(make_root(tmp_path))
    card = files["scorecard.svg"]
    assert "Claude Sonnet 5.5" in card and "GPT-6.1 Sol" in card
    assert gc.GREEN in card and gc.RED in card


def test_small_cost_share_keeps_the_svg_valid(tmp_path):
    root = make_root(tmp_path)
    lines = (root / "results" / "r.jsonl").read_text().splitlines()
    rows = [json.loads(l) for l in lines]
    for r in rows:
        if r["model"].startswith("openai"):
            r["cost_usd"] = 0.0001
    (root / "results" / "r.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    files = gc.build(root)
    for svg in files.values():
        ET.fromstring(svg)
    assert "under 1% of spend" in files["cost_by_family.svg"]


def test_every_family_has_a_logo_and_bars_run_from_low_to_high(tmp_path):
    from scripts.chart_icons import ICONS
    assert set(ICONS) == set(gc.FAMILIES) - {"Other"}
    files = gc.build(make_root(tmp_path))
    board = files["leaderboard.svg"]
    assert board.index("GPT-6.1 Sol") < board.index("Claude Sonnet 5.5")  # lower score first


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
    assert dark["leaderboard.svg"] != light["leaderboard.svg"]
    assert gc.THEMES["light"]["BG"] in light["leaderboard.svg"] and gc.THEMES["dark"]["BG"] in dark["leaderboard.svg"]
    for svg in light.values():
        ET.fromstring(svg)
    page = gc.page(dark, light)
    assert 'id="t"' in page and 'class="light"' in page
    block = gc.readme_block(dark, 0.0, "docs/charts")
    assert "prefers-color-scheme: dark" in block and "docs/charts/light/hero.svg" in block
