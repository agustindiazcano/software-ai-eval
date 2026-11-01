#!/usr/bin/env python3
"""Scan files for credentials. Prints path:line and the rule, never the value."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts._repo import list_files, looks_binary  # noqa: E402

RULES = {
    "anthropic-key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "openai-style-key": re.compile(r"sk-[A-Za-z0-9_\-]{32,}"),
    "github-token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "aws-access-key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "google-api-key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "private-key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "assigned-credential": re.compile(
        r"""(?i)\b(?:api[_-]?key|secret|token|passwd|password)\b\s*[:=]\s*["'][A-Za-z0-9_\-/+=]{20,}["']"""
    ),
}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str


def scan_text(text: str, path: str) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for rule, pattern in RULES.items():
            if pattern.search(line):
                findings.append(Finding(path, number, rule))
    return findings


def scan_paths(paths, root: Path) -> list[Finding]:
    root = Path(root)
    findings: list[Finding] = []
    for p in paths:
        p = Path(p)
        full = p if p.is_absolute() else root / p
        try:
            data = full.read_bytes()
        except OSError:
            continue
        if looks_binary(data):
            continue
        try:
            rel = full.relative_to(root).as_posix()
        except ValueError:
            rel = full.as_posix()
        findings.extend(scan_text(data.decode("utf-8", errors="replace"), rel))
    return findings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".")
    ap.add_argument("paths", nargs="*", help="files to scan (default: every committable file)")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    paths = args.paths or [root / n for n in list_files(root)]
    findings = scan_paths(paths, root)
    for f in findings:
        print(f"{f.path}:{f.line}: possible secret ({f.rule})")
    print(f"scan_secrets: {len(findings)} finding(s) in {len(paths)} file(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
