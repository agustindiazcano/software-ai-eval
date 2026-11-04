#!/usr/bin/env python3
"""Check the writing style of shipped Markdown files.

Rules (see AGENTS.md): no em dashes, no emojis, none of the banned words.
Scope: README.md, PROVENANCE.md, docs/EVAL_PROTOCOL.md and, per task,
NOTES.md, REVIEW.md and prompt.md. Process notes (PENDING, LASTCONTEXT, briefs)
are out of scope.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts._repo import list_files  # noqa: E402

BANNED = ("honest", "honestly", "genuine", "genuinely", "truly", "frankly",
          "rigorous", "rigorously", "robust", "robustly")
BANNED_RE = re.compile(r"\b(" + "|".join(BANNED) + r")\b", re.IGNORECASE)
EMOJI_RE = re.compile(
    "[←-⇿⌀-⏿①-⓿■-➿⤀-⥿"
    "⬀-⯿\U0001F000-\U0001FAFF️‍]"
)
EM_DASH = "—"

ROOT_FILES = {"README.md", "PROVENANCE.md", "docs/EVAL_PROTOCOL.md"}
TASK_FILES = {"NOTES.md", "REVIEW.md", "prompt.md"}


@dataclass(frozen=True)
class Issue:
    line: int
    kind: str
    detail: str


def find_issues(text: str) -> list[Issue]:
    issues: list[Issue] = []
    for n, line in enumerate(text.splitlines(), start=1):
        if EM_DASH in line:
            issues.append(Issue(n, "em dash", EM_DASH))
        for m in EMOJI_RE.finditer(line):
            issues.append(Issue(n, "emoji", f"U+{ord(m.group()):04X}"))
        for m in BANNED_RE.finditer(line):
            issues.append(Issue(n, "banned word", m.group().lower()))
    return issues


def in_scope(files: list[str]) -> list[str]:
    out = []
    for f in files:
        parts = f.split("/")
        if f in ROOT_FILES or (
            len(parts) == 4 and parts[0] == "tasks" and parts[3] in TASK_FILES
        ):
            out.append(f)
    return sorted(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = ap.parse_args(argv)
    root = Path(args.root)
    failures = 0
    for rel in in_scope(list_files(root)):
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
        for i in find_issues(text):
            print(f"{rel}:{i.line}: {i.kind}: {i.detail}")
            failures += 1
    if failures:
        print(f"style check failed: {failures} issue(s)")
        return 1
    print("style check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
