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
