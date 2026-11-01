"""Structure checks for docs/submission (skeleton only, no result claims)."""

from __future__ import annotations

import re
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "docs" / "submission"
FILES = ["README_SKELETON.md", "VIDEO_OUTLINE.md", "DESCRIPTION.md", "CHECKLIST.md"]


def test_all_files_exist():
    for name in FILES:
        assert (DIR / name).is_file(), name


def test_skeleton_lists_eleven_sections_and_marks_each():
    rows = [l for l in (DIR / "README_SKELETON.md").read_text(encoding="utf-8").splitlines()
            if re.match(r"\| \d+ \|", l)]
    assert len(rows) == 11
    for r in rows:
        assert re.search(r"\| (auto|owner|auto \+ owner) \|", r), r


def test_owner_sections_are_marked_todo():
    rows = [l for l in (DIR / "README_SKELETON.md").read_text(encoding="utf-8").splitlines()
            if re.match(r"\| (2|10|11) \|", l)]
    assert len(rows) == 3 and all("TODO(owner)" in r for r in rows)


def test_no_em_dash_or_emoji():
    for name in FILES:
        text = (DIR / name).read_text(encoding="utf-8")
        assert "—" not in text, name
        assert not re.search("[\U0001F000-\U0001FAFF☀-➿]", text), name


def test_no_result_numbers_in_description():
    text = (DIR / "DESCRIPTION.md").read_text(encoding="utf-8")
    assert "[headline finding" in text.lower() and not re.search(r"\b\d+(\.\d+)?%", text)
