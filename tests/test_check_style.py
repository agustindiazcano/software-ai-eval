"""Tests for scripts/check_style.py (writing-style check for shipped files)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import check_style  # noqa: E402

EM = "—"


def test_clean_text_has_no_findings():
    assert check_style.find_issues("Short and specific. Uses a hyphen - fine.") == []


def test_em_dash_is_flagged():
    issues = check_style.find_issues(f"a {EM} b")
    assert [i.kind for i in issues] == ["em dash"]
    assert issues[0].line == 1


def test_emoji_is_flagged():
    issues = check_style.find_issues("line one\nok \U0001F600 done")
    assert [(i.kind, i.line) for i in issues] == [("emoji", 2)]


def test_traffic_light_and_check_marks_are_emoji():
    kinds = {i.kind for i in check_style.find_issues("\U0001F534 ✅")}
    assert kinds == {"emoji"}


def test_banned_words_flagged_case_insensitive_whole_word():
    text = "Honestly this is Robust and truly genuine, frankly rigorous."
    words = sorted(i.detail for i in check_style.find_issues(text))
    assert words == ["frankly", "genuine", "honestly", "rigorous", "robust", "truly"]


def test_banned_word_inside_other_word_is_not_flagged():
    assert check_style.find_issues("The honesty module and robustness tests") == []


def test_in_scope_selects_shipped_files_only():
    files = [
        "README.md", "PROVENANCE.md", "docs/EVAL_PROTOCOL.md",
        "tasks/terraform/x/NOTES.md", "tasks/terraform/x/REVIEW.md",
        "tasks/terraform/x/prompt.md", "PENDING.md", "LASTCONTEXT.md",
        "docs/briefs/handoff.md", "AGENTS.md", "tasks/terraform/x/environment/a.md",
    ]
    assert check_style.in_scope(files) == [
        "PROVENANCE.md", "README.md", "docs/EVAL_PROTOCOL.md",
        "tasks/terraform/x/NOTES.md", "tasks/terraform/x/REVIEW.md",
        "tasks/terraform/x/prompt.md",
    ]


def test_cli_fails_with_reason_and_passes_on_clean_repo(tmp_path):
    (tmp_path / "README.md").write_text(f"bad {EM} text\n", encoding="utf-8")
    script = ROOT / "scripts" / "check_style.py"
    bad = subprocess.run([sys.executable, str(script), "--root", str(tmp_path)],
                         capture_output=True, text=True)
    assert bad.returncode == 1
    assert "README.md:1" in bad.stdout and "em dash" in bad.stdout
    (tmp_path / "README.md").write_text("clean text\n", encoding="utf-8")
    good = subprocess.run([sys.executable, str(script), "--root", str(tmp_path)],
                          capture_output=True, text=True)
    assert good.returncode == 0
