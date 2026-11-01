"""Helpers shared by the repository scripts."""

from __future__ import annotations

import subprocess
from pathlib import Path

ALWAYS_SKIP_DIRS = {".git"}


def list_files(root: Path) -> list[str]:
    """Repo-relative POSIX paths of files that would be committed or shipped.

    Inside a git work tree this is tracked plus untracked-but-not-ignored files,
    so anything in ``.gitignore`` is never listed. Outside git it walks the tree.
    """
    root = Path(root)
    if (root / ".git").exists():
        try:
            out = subprocess.run(
                ["git", "ls-files", "-co", "--exclude-standard", "-z"],
                cwd=root, capture_output=True, check=True, timeout=60,
            ).stdout.decode("utf-8", errors="replace")
            names = [n for n in out.split("\0") if n]
            return sorted(n for n in names if (root / n).is_file())
        except (OSError, subprocess.SubprocessError):
            pass
    found: list[str] = []
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if any(part in ALWAYS_SKIP_DIRS for part in rel.parts):
            continue
        if path.is_file():
            found.append(rel.as_posix())
    return sorted(found)


def looks_binary(data: bytes) -> bool:
    return b"\x00" in data[:8000]
