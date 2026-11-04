"""Load a local `.env` file into the process environment.

The harness reads credentials only from environment variables. This loader lets the owner keep them in the
git-ignored `.env` file (names are listed in `.env.example`). Rules: a variable that is already set in the
environment is never overridden, an empty value is skipped, and the function returns the NAMES it set,
never the values, so nothing secret can reach a log line.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def _clean(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def load_env_file(path) -> list[str]:
    """Set the variables found in `path` that are not already set; return the names that were set."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    loaded: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        line = line.removeprefix("export ")
        name, _, value = line.partition("=")
        name, value = name.strip(), _clean(value)
        if not NAME.match(name) or not value or os.environ.get(name):
            continue
        os.environ[name] = value
        loaded.append(name)
    return loaded
