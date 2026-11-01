#!/usr/bin/env python3
"""Detect organizer text in the repository without storing it.

``build`` reads the organizer documents (kept outside the repo) and writes only
the SHA-256 of every 8-word shingle (lower-cased alphanumeric words) to a hashes
file that is committed. ``check`` hashes the shingles of every committable file
and fails if any matches. Output lists file names and match counts, never text.

Limit: it only catches verbatim runs of 8 or more consecutive words, so it
guards against copy-paste, not against paraphrase.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts._repo import list_files, looks_binary  # noqa: E402

SHINGLE_WORDS = 8
DEFAULT_HASHES = Path(__file__).resolve().parent / "organizer_shingles.sha256"
MAX_FILE_BYTES = 5 * 1024 * 1024


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def shingle_hashes(text: str) -> set[str]:
    w = words(text)
    return {
        hashlib.sha256(" ".join(w[i : i + SHINGLE_WORDS]).encode("utf-8")).hexdigest()
        for i in range(len(w) - SHINGLE_WORDS + 1)
    }


def build(sources, out: Path) -> int:
    hashes: set[str] = set()
    for src in sources:
        hashes |= shingle_hashes(Path(src).read_text(encoding="utf-8", errors="replace"))
    Path(out).write_text("\n".join(sorted(hashes)) + ("\n" if hashes else ""), encoding="utf-8")
    return len(hashes)


@dataclass(frozen=True)
class Hit:
    path: str
    matches: int


def check(root: Path, hashes_path: Path) -> list[Hit]:
    root = Path(root)
    known = set(Path(hashes_path).read_text(encoding="utf-8").split())
    hashes_resolved = Path(hashes_path).resolve()
    hits: list[Hit] = []
    for rel in list_files(root):
        full = root / rel
        if full.resolve() == hashes_resolved:
            continue
        try:
            if full.stat().st_size > MAX_FILE_BYTES:
                continue
            data = full.read_bytes()
        except OSError:
            continue
        if looks_binary(data):
            continue
        n = len(shingle_hashes(data.decode("utf-8", errors="replace")) & known)
        if n:
            hits.append(Hit(rel, n))
    return sorted(hits, key=lambda h: h.path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--source", nargs="+", required=True)
    b.add_argument("--out", default=str(DEFAULT_HASHES))
    c = sub.add_parser("check")
    c.add_argument("--root", default=".")
    c.add_argument("--hashes", default=str(DEFAULT_HASHES))
    args = ap.parse_args(argv)
    if args.cmd == "build":
        n = build(args.source, Path(args.out))
        print(f"wrote {n} hash(es) to {args.out}")
        return 0
    if not Path(args.hashes).is_file():
        print(f"hashes file not found: {args.hashes}")
        return 2
    hits = check(Path(args.root).resolve(), Path(args.hashes))
    for h in hits:
        print(f"{h.path}: {h.matches} matching 8-word shingle(s) of organizer text")
    print(f"check_organizer_text: {len(hits)} file(s) with matches")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
