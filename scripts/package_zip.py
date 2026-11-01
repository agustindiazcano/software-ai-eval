#!/usr/bin/env python3
"""Build the submission ZIP and refuse to build anything unsafe.

Fails (no ZIP is written) on: total size over 50 MB, any video file, any secret
pattern, any absolute local path, ``.terraform/``, ``.env``, Terraform state,
caches, virtualenvs and binaries. Tasks whose ``metadata.json`` does not say
``"reviewed_by_owner": true`` are excluded (with their reference and graders),
and the excluded tasks are printed. Files listed in ``EXCLUDED_FILES`` /
``EXCLUDED_PREFIXES`` are process notes and never shipped.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts._repo import list_files, looks_binary  # noqa: E402
from scripts.scan_secrets import scan_text  # noqa: E402

MAX_BYTES = 50 * 1024 * 1024
FALLBACK_BYTES = 45 * 1024 * 1024  # above this, only representative transcripts ship (with explicit consent)
EXCLUDED_FILES = {"PENDING.md", "LASTCONTEXT.md", "docs/PLAN.md", "docs/POOL.md", "docs/STATUS.md", "docs/RUN_DECISIONS.md"}
EXCLUDED_PREFIXES = ("docs/legacy/", "docs/informal/", "docs/briefs/", "dist/", ".git/", "results/pilot/", "transcripts/pilot/", ".dry_run/", "blind/")
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg"}
BINARY_EXT = {
    ".exe", ".dll", ".so", ".dylib", ".pyc", ".pyd", ".whl", ".class", ".o", ".a",
    ".bsp", ".zip", ".tar", ".gz", ".7z", ".jar", ".tfstate",
}
ALLOWED_BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf"}
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache"}
VENV_DIRS = {".venv", "venv", "env", "node_modules"}
ABS_PATH_PATTERNS = [
    re.compile(r"[A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]"),
    re.compile(r"(?<![\w.])/home/[\w.\-]+/"),
    re.compile(r"(?<![\w.])/Users/[\w.\-]+/"),
]


class PackageError(Exception):
    pass


@dataclass
class Plan:
    included: list[str] = field(default_factory=list)
    excluded_tasks: list[str] = field(default_factory=list)
    excluded_other: list[str] = field(default_factory=list)


def _task_key(rel: str) -> str | None:
    parts = PurePosixPath(rel).parts
    if len(parts) >= 4 and parts[0] == "tasks":
        return f"{parts[1]}/{parts[2]}"
    return None


def _reviewed(root: Path, key: str) -> bool:
    meta = root / "tasks" / key / "metadata.json"
    try:
        return json.loads(meta.read_text(encoding="utf-8")).get("reviewed_by_owner") is True
    except (OSError, ValueError):
        return False


def plan(root: Path) -> Plan:
    root = Path(root)
    files = list_files(root)
    task_keys = {k for k in (_task_key(f) for f in files) if k}
    unreviewed = {k for k in task_keys if not _reviewed(root, k)}
    result = Plan(excluded_tasks=sorted(unreviewed))
    for rel in files:
        parts = PurePosixPath(rel).parts
        if rel in EXCLUDED_FILES or rel.startswith(EXCLUDED_PREFIXES):
            result.excluded_other.append(rel)
            continue
        key = _task_key(rel)
        if key is None and len(parts) >= 3 and parts[0] in {"reference", "graders"}:
            stem = PurePosixPath(parts[-1]).stem if parts[0] == "graders" else None
            name = parts[2] if parts[0] == "reference" else (stem[5:] if stem.startswith("test_") else stem)
            key = f"{parts[1]}/{name}"
        if key in unreviewed:
            continue
        result.included.append(rel)
    return result


def violations(root: Path, included: list[str]) -> list[str]:
    root = Path(root)
    problems: list[str] = []
    total = 0
    for rel in included:
        p = PurePosixPath(rel)
        parts, name, ext = p.parts, p.name, p.suffix.lower()
        full = root / rel
        total += full.stat().st_size
        if ext in VIDEO_EXT:
            problems.append(f"video file: {rel}")
        if ".terraform" in parts:
            problems.append(f".terraform directory content: {rel}")
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            problems.append(f".env file: {rel}")
        if ext == ".tfstate" or ".tfstate." in name or name == "tfplan":
            problems.append(f"terraform state or plan: {rel}")
        if any(d in CACHE_DIRS for d in parts):
            problems.append(f"cache directory content: {rel}")
        if any(d in VENV_DIRS for d in parts):
            problems.append(f"virtualenv or dependency directory content: {rel}")
        data = full.read_bytes()
        if ext in BINARY_EXT or (ext not in ALLOWED_BINARY_EXT and looks_binary(data)):
            problems.append(f"binary file: {rel}")
            continue
        if ext in ALLOWED_BINARY_EXT or ext in VIDEO_EXT:
            continue
        text = data.decode("utf-8", errors="replace")
        for f in scan_text(text, rel):
            problems.append(f"secret pattern ({f.rule}): {rel}:{f.line}")
        for i, line in enumerate(text.splitlines(), start=1):
            if any(pat.search(line) for pat in ABS_PATH_PATTERNS):
                problems.append(f"absolute local path: {rel}:{i}")
    if total > MAX_BYTES:
        problems.append(f"size {total} bytes exceeds the {MAX_BYTES} byte limit")
    return problems


def build(root: Path, out: Path, allow_fallback: bool = False) -> Path:
    root, out = Path(root), Path(out)
    pl = plan(root)
    included = list(pl.included)
    total_raw = sum((root / f).stat().st_size for f in included)
    left_out: list[str] = []
    if total_raw > FALLBACK_BYTES:
        left_out = [f for f in included if f.startswith("transcripts/") and not f.startswith("transcripts/representative/")]
        if left_out and not allow_fallback:
            listing = "\n  ".join(left_out[:50]) + (f"\n  ... and {len(left_out) - 50} more" if len(left_out) > 50 else "")
            raise PackageError(
                f"the package is {total_raw} bytes, over the {FALLBACK_BYTES} byte soft limit. "
                f"These transcripts would be left out (the representative set and all results stay):\n  {listing}\n"
                "Nothing was built. Re-run with --allow-fallback to build without them, or reduce the size."
            )
        dropped = set(left_out)
        included = [f for f in included if f not in dropped]
    problems = violations(root, included)
    if problems:
        raise PackageError("refusing to package:\n  " + "\n  ".join(problems))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".part")
    total = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in included:
            z.write(root / rel, rel)
            total += (root / rel).stat().st_size
        if left_out:
            z.writestr("transcripts/LEFT_OUT.txt", "Transcripts left out to stay under the size limit:\n" + "\n".join(left_out) + "\n")
    size = tmp.stat().st_size
    if size > MAX_BYTES:
        tmp.unlink()
        raise PackageError(f"zip size {size} bytes exceeds the {MAX_BYTES} byte limit")
    tmp.replace(out)
    print("Files in the ZIP:")
    for rel in included:
        print(f"  {rel}  ({(root / rel).stat().st_size} bytes)")
    if pl.excluded_tasks:
        print("Excluded (not reviewed_by_owner): " + ", ".join(pl.excluded_tasks))
    print(f"Excluded process notes: {len(pl.excluded_other)} file(s)")
    shipped = [f for f in included if f.startswith(("transcripts/", "results/"))]
    print(f"Transcripts and results: {len(shipped)} file(s), {sum((root / f).stat().st_size for f in shipped)} bytes")
    if left_out:
        print(f"LEFT OUT (fallback): {len(left_out)} transcript(s), listed in transcripts/LEFT_OUT.txt")
    print(f"Total: {len(included)} files, {total} bytes uncompressed, {size} bytes zipped -> {out}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="dist/submission.zip")
    ap.add_argument("--allow-fallback", action="store_true", help="above 45 MB, ship representative transcripts only and list what was left out")
    args = ap.parse_args(argv)
    try:
        build(Path(args.root).resolve(), Path(args.out), allow_fallback=args.allow_fallback)
    except PackageError as exc:
        print(exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
