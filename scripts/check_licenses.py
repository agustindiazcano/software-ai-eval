#!/usr/bin/env python3
"""Fail if an installed dependency is GPL or AGPL (wraps pip-licenses).

LGPL and unknown licences are reported as warnings for the owner to review.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

_LGPL_PHRASES = re.compile(
    r"lgpl|lesser general public license|library general public license", re.I
)


def classify(entries: list[dict]) -> tuple[list[dict], list[dict]]:
    bad: list[dict] = []
    warn: list[dict] = []
    for entry in entries:
        lic = str(entry.get("License", "UNKNOWN"))
        low = lic.lower()
        if re.search(r"agpl|affero", low):
            bad.append(entry)
            continue
        without_lgpl = _LGPL_PHRASES.sub(" ", low)
        if re.search(r"gpl|general public license", without_lgpl):
            bad.append(entry)
        elif _LGPL_PHRASES.search(low) or low.strip() in {"", "unknown"}:
            warn.append(entry)
    return bad, warn


def list_installed() -> list[dict]:
    try:
        out = subprocess.run(
            [sys.executable, "-m", "piplicenses", "--format=json"],
            capture_output=True, text=True, check=True, timeout=300,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"pip-licenses is not available or failed: {exc}") from exc
    return json.loads(out)


def main(argv=None, lister=list_installed) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    entries = lister()
    bad, warn = classify(entries)
    for e in warn:
        print(f"warning: {e['Name']} {e.get('Version', '')}: {e.get('License')}")
    for e in bad:
        print(f"FORBIDDEN: {e['Name']} {e.get('Version', '')}: {e.get('License')}")
    print(f"check_licenses: {len(entries)} package(s), {len(bad)} forbidden, {len(warn)} warning(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
