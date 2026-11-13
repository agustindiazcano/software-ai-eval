"""Tests for the README executive overview (scripts/publish_overview.py and README structure)."""

import re
from pathlib import Path

from scripts import publish_inventory as inv
from scripts import publish_overview as ov

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    "## 1. What It Tests",
    "## 2. Who It Is For and Why It Matters",
    "## 3. Task Overview",
    "## 4. Grading & Validation",
    "## 5. Main Results & Failure Analysis",
    "## 6. Representative Transcripts",
    "## 7. Reproducibility, Cost & Runtime",
    "## 8. Provenance",
    "## Full Documentation Index",
]


def test_every_task_has_a_why_hard_entry():
    _bench, tasks = inv.load_catalog(ROOT)
    for b in inv.discover_benchmarks(ROOT):
        for t in b.tasks:
            assert tasks.get(t.technical_id, {}).get("why_hard"), t.technical_id


def test_readme_has_rubric_sections_in_order_and_collapsible_full_docs():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    positions = [text.index(h) for h in REQUIRED]
    assert positions == sorted(positions)
    details = text.index("<details>\n<summary><strong>Click to expand: Full Technical Documentation")
    assert positions[-1] < details
    assert text.rstrip().endswith("</details>")
    for name in ov.BLOCKS:
        assert f"<!-- {name}:START -->" in text and f"<!-- {name}:END -->" in text


def test_overview_blocks_are_up_to_date(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text((ROOT / "README.md").read_text(encoding="utf-8"), encoding="utf-8")
    ov.update_readme(readme, ROOT)
    assert readme.read_text(encoding="utf-8") == (ROOT / "README.md").read_text(encoding="utf-8")


def test_transcript_links_exist_and_no_local_paths():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for link in re.findall(r"\]\((transcripts/[^)]+)\)", text):
        assert (ROOT / link).is_file(), link
    assert not re.search(r"[A-Za-z]:[\\]Users", text)


def test_cost_table_adds_all_in_spend_with_failed_probe_and_superseded_runs(tmp_path):
    import json

    def row(run, trial, cost, status="ok"):
        return {"run_id": run, "model": "m1", "model_id": "x", "domain": "d", "task": "t", "trial": trial, "status": status,
                "passed": status == "ok", "reason": "ok", "cost_usd": cost, "wall_s": 1.0, "final": True, "fake": False,
                "date": "2026-11-08T00:00:00+00:00", "settings": {}, "transcript": "m1/d/t/trial_1.txt"}

    res = tmp_path / "results"
    (res / "superseded").mkdir(parents=True)
    (res / "a.jsonl").write_text(json.dumps(row("a", 1, 1.0)) + "\n" + json.dumps(row("a", 2, 0.5, "infra_error")) + "\n")
    (res / "b.jsonl").write_text(json.dumps(row("b", 1, 2.0)) + "\n")
    (res / "probe_p.jsonl").write_text(json.dumps(row("p", 1, 0.25)) + "\n")
    (res / "superseded" / "s.jsonl").write_text(json.dumps(row("s", 1, 4.0)) + "\n")
    table = ov.render_cost(tmp_path, ov.sm.load_rows(res))
    assert "All-in spend (USD)" in table
    assert "7.7500" in table  # 1.0 + 0.5 failed + 2.0 rerun + 0.25 probe + 4.0 superseded
    assert "2.0000" in table  # the valid latest run still shows its own cost


def test_scale_block_is_generated_from_results_and_no_stale_entry_count():
    rows = ov.sm.latest_runs(ov.sm.load_rows(ROOT / "results"))
    entries = {r["model"] for r in rows}
    trials = len(rows)
    out = ov.render_scale(ROOT, ov.sm.load_rows(ROOT / "results"))
    assert f"**{len(entries)} model entries**" in out
    assert f"{trials:,} deterministic evaluation trials" in out
    assert "USD all-in API spend" in out
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "OVERVIEW_SCALE" in ov.BLOCKS or "<!-- OVERVIEW_SCALE:START -->" in text
    assert "$79.56" not in text and "**16 model entries" not in text
