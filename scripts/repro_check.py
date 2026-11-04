#!/usr/bin/env python3
"""Clean-room reproduction check of the submission ZIP.

Static checks (always, seconds): the ZIP opens and has no unsafe paths; the files a reader
needs are there; every task, reference and grader hash matches ``results/manifest.json``;
the package rules hold (size, videos, secrets, absolute local paths, binaries, state);
``results/SUMMARY.md`` is exactly what ``scripts/summarize.py`` regenerates from the shipped
results. ``--full`` adds a fresh virtualenv, the pinned install, ``pytest -q`` and an offline
``--regrade`` of every shipped results file. No provider is ever called.

Exit code 0 when every check passes, 1 otherwise. Run it again on the final ZIP.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_eval  # noqa: E402
from scripts import package_zip, summarize  # noqa: E402

REQUIRED_FILES = ("README.md", "requirements.txt", "run_eval.py", "results/manifest.json", "results/SUMMARY.md")
Runner = Callable[[list, Path], int]


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


def _unsafe_names(names: list[str]) -> list[str]:
    bad = []
    for name in names:
        p = PurePosixPath(name.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts or (p.parts and ":" in p.parts[0]):
            bad.append(name)
    return bad


def _safe_to_clear(work: Path, zip_path: Path) -> bool:
    work = work.resolve()
    protected = [Path.cwd().resolve(), zip_path.resolve(), Path.home().resolve()]
    return len(work.parts) >= 3 and not any(work == p or work in p.parents for p in protected)


def _extract(zip_path: Path, work: Path) -> tuple[Path | None, CheckResult]:
    try:
        with zipfile.ZipFile(zip_path) as z:
            bad_member = z.testzip()
            if bad_member:
                return None, CheckResult("integrity", False, f"corrupt member: {bad_member}")
            unsafe = _unsafe_names(z.namelist())
            if unsafe:
                return None, CheckResult("integrity", False, "unsafe path in ZIP: " + ", ".join(unsafe[:5]))
            root = work / "extracted"
            root.mkdir(parents=True)
            z.extractall(root)
    except (zipfile.BadZipFile, OSError) as exc:
        return None, CheckResult("integrity", False, f"cannot open ZIP: {exc}")
    return root, CheckResult("integrity", True, "ZIP opens and every path is relative")


def _files(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def _check_required(root: Path) -> CheckResult:
    missing = [f for f in REQUIRED_FILES if not (root / f).is_file()]
    return CheckResult("required_files", not missing, ("missing: " + ", ".join(missing)) if missing else "all present")


def _check_manifest(root: Path) -> CheckResult:
    path = root / "results" / "manifest.json"
    if not path.is_file():
        return CheckResult("manifest", False, "no results/manifest.json")
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))["tasks"]
        current = run_eval.compute_manifest(root)["tasks"]
    except (ValueError, KeyError, run_eval.ConfigError) as exc:
        return CheckResult("manifest", False, f"cannot compare: {type(exc).__name__}: {exc}")
    changed = sorted(k for k in set(saved) | set(current) if saved.get(k) != current.get(k))
    if changed:
        return CheckResult("manifest", False, "hash mismatch for: " + ", ".join(changed))
    return CheckResult("manifest", True, f"{len(current)} task(s) match the freeze")


def _check_package_rules(root: Path) -> CheckResult:
    problems = package_zip.violations(root, _files(root))
    if problems:
        return CheckResult("package_rules", False, "; ".join(problems[:5]) + (f" (+{len(problems) - 5} more)" if len(problems) > 5 else ""))
    return CheckResult("package_rules", True, "no video, secret, absolute path, binary, state or size problem")


def _check_summary(root: Path) -> CheckResult:
    shipped = root / "results" / "SUMMARY.md"
    if not shipped.is_file():
        return CheckResult("summary", False, "no results/SUMMARY.md")
    with tempfile.TemporaryDirectory(prefix="repro_summary_") as tmp:
        out = Path(tmp) / "SUMMARY.md"
        code = summarize.main(["--results", str(root / "results"), "--root", str(root), "--out", str(out)])
        if code != 0 or not out.is_file():
            return CheckResult("summary", False, f"summarize exited {code}")
        same = out.read_text(encoding="utf-8").replace("\r\n", "\n") == shipped.read_text(encoding="utf-8").replace("\r\n", "\n")
    return CheckResult("summary", same, "regenerated tables are identical" if same else "SUMMARY.md differs from the tables regenerated from results/")


def _subprocess_runner(cmd: list, cwd: Path) -> int:
    return subprocess.run([str(c) for c in cmd], cwd=cwd, timeout=3600).returncode


def run_full(root: Path, runner: Runner = _subprocess_runner, venv_dir: Path | None = None) -> list[CheckResult]:
    """Fresh venv, pinned install, test suite and offline regrade of each shipped results file."""
    root = Path(root)
    venv = Path(venv_dir) if venv_dir else root.parent / "venv"
    python = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    results: list[CheckResult] = []

    def step(name: str, cmd: list) -> bool:
        started = time.monotonic()
        code = runner(cmd, root)
        results.append(CheckResult(name, code == 0, f"exit {code} in {time.monotonic() - started:.1f} s"))
        return code == 0

    if not step("venv", [sys.executable, "-m", "venv", venv]):
        return results
    install = [python, "-m", "pip", "install", "-r", "requirements.txt"]
    for extra in sorted(root.glob("requirements-*.txt")):
        install += ["-r", extra.name]
    if not step("install", install):
        return results
    step("tests", [python, "-m", "pytest", "-q"])
    for results_file in sorted((root / "results").glob("*.jsonl")):
        step(f"regrade {results_file.name}", [python, "run_eval.py", "--regrade", results_file.relative_to(root).as_posix()])
    return results


def run_checks(zip_path: Path, work: Path, full: bool = False) -> list[CheckResult]:
    """Extract the ZIP into a cleared work directory and run every check."""
    zip_path, work = Path(zip_path), Path(work)
    if work.exists():
        if not _safe_to_clear(work, zip_path):
            return [CheckResult("integrity", False, f"refusing to clear {work}: it holds the ZIP, the current directory or the home directory")]
        shutil.rmtree(work)
    work.mkdir(parents=True)
    root, integrity = _extract(zip_path, work)
    results = [integrity]
    if root is None:
        return results
    results += [_check_required(root), _check_manifest(root), _check_package_rules(root), _check_summary(root)]
    if full and all(r.passed for r in results):
        results += run_full(root, venv_dir=work / "venv")
    return results


def format_table(results: list[CheckResult]) -> str:
    width = max(len(r.name) for r in results)
    return "\n".join(f"{r.name.ljust(width)}  {'PASS' if r.passed else 'FAIL'}  {r.detail}" for r in results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", help="path to the submission ZIP")
    parser.add_argument("--work", default=str(Path(tempfile.gettempdir()) / "repro_check"), help="scratch directory, cleared first")
    parser.add_argument("--full", action="store_true", help="also create a venv, install pins, run pytest and --regrade")
    args = parser.parse_args(argv)
    started = time.monotonic()
    results = run_checks(Path(args.zip), Path(args.work), full=args.full)
    print(format_table(results))
    print(f"runtime: {time.monotonic() - started:.1f} s")
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
