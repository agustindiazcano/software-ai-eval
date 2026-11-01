"""Tests for scripts/gen_provenance_table.py."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import gen_provenance_table as g  # noqa: E402

HEADER = "| Task | Suite | Origin | Reference | Taken | Date |\n|---|---|---|---|---|---|\n"
SECTION = "## Per-task provenance\n\nintro text\n\n"


def doc(*rows: str) -> str:
    return "# P\n\n" + SECTION + HEADER + "".join(r + "\n" for r in rows) + "\n## Next\n\ntext\n"


def row(task: str, origin: str = "new") -> str:
    return f"| `{task}` | s | {origin} | ref | idea only | 2026-10-31 |"


def make_repo(tmp_path: Path, tasks: list[str], rows: list[str]) -> Path:
    for t in tasks:
        d = tmp_path / "tasks" / "dom" / t
        d.mkdir(parents=True)
        (d / "metadata.json").write_text("{}", encoding="utf-8")
    (tmp_path / "PROVENANCE.md").write_text(doc(*rows), encoding="utf-8")
    return tmp_path


def test_parse_rows_returns_task_keyed_records():
    rows = g.parse_rows(doc(row("a"), row("b", "idea: proj")))
    assert [r["task"] for r in rows] == ["a", "b"]
    assert rows[1]["origin"] == "idea: proj"


def test_parse_rows_ignores_other_tables():
    text = doc(row("a")) + "\n| Task | X |\n|---|---|\n| `zzz` | y |\n"
    assert [r["task"] for r in g.parse_rows(text)] == ["a"]


def test_missing_row_is_reported():
    missing = g.missing_tasks(["a", "b"], g.parse_rows(doc(row("a"))))
    assert missing == ["b"]


def test_row_for_unknown_task_is_reported():
    extra = g.extra_rows(["a"], g.parse_rows(doc(row("a"), row("ghost"))))
    assert extra == ["ghost"]


def test_origin_must_be_known_category():
    with pytest.raises(ValueError, match="origin"):
        g.validate_rows(g.parse_rows(doc(row("a", "somewhere"))))


def test_known_origins_accepted():
    rows = g.parse_rows(doc(
        row("a", "new"), row("b", "idea: qwind-qaoa-windfarm"),
        row("c", "public: Terraform docs"), row("d", "synthetic from professional work"),
    ))
    g.validate_rows(rows)


def test_render_table_has_header_and_one_line_per_task():
    out = g.render(g.parse_rows(doc(row("a"), row("b"))))
    lines = out.strip().splitlines()
    assert lines[0].startswith("| Task |") and len(lines) == 4


def test_cli_prints_table_when_complete(tmp_path):
    repo = make_repo(tmp_path, ["a", "b"], [row("a"), row("b")])
    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_provenance_table.py"),
                        "--root", str(repo)], capture_output=True, text=True)
    assert r.returncode == 0 and "`a`" in r.stdout and "`b`" in r.stdout


def test_cli_fails_when_task_has_no_row(tmp_path):
    repo = make_repo(tmp_path, ["a", "b"], [row("a")])
    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_provenance_table.py"),
                        "--root", str(repo)], capture_output=True, text=True)
    assert r.returncode == 1 and "b" in r.stdout + r.stderr and "no provenance row" in r.stdout + r.stderr


def test_update_readme_replaces_marked_block(tmp_path):
    repo = make_repo(tmp_path, ["a"], [row("a")])
    (repo / "README.md").write_text(
        "x\n<!-- PROVENANCE:START -->\nold\n<!-- PROVENANCE:END -->\ny\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_provenance_table.py"),
                        "--root", str(repo), "--update-readme"], capture_output=True, text=True)
    text = (repo / "README.md").read_text(encoding="utf-8")
    assert r.returncode == 0 and "old" not in text and "`a`" in text and text.startswith("x\n") and text.endswith("y\n")


def test_real_repo_is_consistent():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_provenance_table.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
