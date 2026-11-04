#!/usr/bin/env python3
"""Generate the per-task provenance table for the README from PROVENANCE.md.

PROVENANCE.md is the source. Its "Per-task provenance" section holds one row per
task with the columns Task, Suite, Origin, Reference, Taken, Date. The script
fails (exit 1) if a task directory has no row, if a row names no task directory,
or if an origin is not one of: ``new``, ``idea: <project>``, ``public: <source>``,
``synthetic from professional work``.

Usage:
    python scripts/gen_provenance_table.py                  # print the table
    python scripts/gen_provenance_table.py --update-readme  # rewrite the README block
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SECTION = "## Per-task provenance"
COLUMNS = ["task", "suite", "origin", "reference", "taken", "date"]
START = "<!-- PROVENANCE:START -->"
END = "<!-- PROVENANCE:END -->"
ORIGIN_PREFIXES = ("idea:", "public:")
ORIGIN_EXACT = ("new", "synthetic from professional work")


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_rows(text: str) -> list[dict]:
    """Rows of the table inside the per-task section (other tables are ignored)."""
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == SECTION)
    except StopIteration:
        return []
    rows: list[dict] = []
    in_table = False
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if not line.startswith("|"):
            if in_table:
                break
            continue
        cells = _cells(line)
        if not in_table:
            if [c.lower() for c in cells] == [c for c in COLUMNS]:
                in_table = True
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        if len(cells) != len(COLUMNS):
            raise ValueError(f"row has {len(cells)} cells, expected {len(COLUMNS)}: {line}")
        row = dict(zip(COLUMNS, cells))
        row["task"] = row["task"].strip("`")
        rows.append(row)
    return rows


def task_names(root: Path) -> list[str]:
    return sorted(p.parent.name for p in (root / "tasks").glob("*/*/metadata.json"))


def missing_tasks(tasks: list[str], rows: list[dict]) -> list[str]:
    have = {r["task"] for r in rows}
    return [t for t in tasks if t not in have]


def extra_rows(tasks: list[str], rows: list[dict]) -> list[str]:
    return [r["task"] for r in rows if r["task"] not in set(tasks)]


def validate_rows(rows: list[dict]) -> None:
    for r in rows:
        o = r["origin"]
        if o not in ORIGIN_EXACT and not o.startswith(ORIGIN_PREFIXES):
            raise ValueError(f"row `{r['task']}`: unknown origin {o!r}")


def render(rows: list[dict]) -> str:
    out = ["| Task | Suite | Origin | Reference | Taken | Date |",
           "|------|-------|--------|-----------|-------|------|"]
    for r in rows:
        out.append(f"| `{r['task']}` | {r['suite']} | {r['origin']} | {r['reference']} "
                   f"| {r['taken']} | {r['date']} |")
    return "\n".join(out) + "\n"


def update_readme(readme: Path, table: str) -> None:
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise ValueError(f"{readme.name} has no {START} ... {END} block")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    readme.write_text(f"{head}{START}\n{table}{END}{tail}", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--update-readme", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root)
    try:
        rows = parse_rows((root / "PROVENANCE.md").read_text(encoding="utf-8"))
        validate_rows(rows)
    except (ValueError, OSError) as exc:
        print(f"provenance check failed: {exc}")
        return 1
    tasks = task_names(root)
    problems = [f"task `{t}` has no provenance row" for t in missing_tasks(tasks, rows)]
    problems += [f"row `{t}` matches no task directory" for t in extra_rows(tasks, rows)]
    if problems:
        print("\n".join(problems))
        return 1
    table = render(rows)
    if args.update_readme:
        try:
            update_readme(root / "README.md", table)
        except (ValueError, OSError) as exc:
            print(f"provenance check failed: {exc}")
            return 1
    else:
        print(table, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
