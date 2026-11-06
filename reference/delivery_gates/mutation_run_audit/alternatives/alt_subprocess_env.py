from decimal import Decimal, ROUND_HALF_UP
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def _purge_bytecode_and_caches(directory: Path) -> None:
    if not directory.is_dir():
        return
    for cache_dir in directory.rglob("__pycache__"):
        if cache_dir.is_dir():
            shutil.rmtree(cache_dir, ignore_errors=True)
    pytest_cache = directory / ".pytest_cache"
    if pytest_cache.is_dir():
        shutil.rmtree(pytest_cache, ignore_errors=True)


def _isolated_pytest_call(work_dir: Path, cache_sink: Path) -> int:
    sanitized_env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PYTEST_", "PYTHON"))
    }
    sanitized_env["PYTHONDONTWRITEBYTECODE"] = "1"
    sanitized_env["PYTHONNOUSERSITE"] = "1"

    cmd = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "-o",
        f"cache_dir={cache_sink}",
    ]
    completed = subprocess.run(
        cmd,
        cwd=str(work_dir),
        env=sanitized_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return completed.returncode


def audit_mutation_runs(runs_dir: str) -> dict[str, dict]:
    base = Path(runs_dir)
    audit_report: dict[str, dict] = {}

    for run_path in sorted(base.iterdir(), key=lambda p: p.name):
        if not run_path.is_dir():
            continue

        run_id = run_path.name
        project_path = run_path / "project"
        tracked_list_path = run_path / "tracked_files.txt"
        report_json_path = run_path / "report.json"

        _purge_bytecode_and_caches(project_path)

        with tempfile.TemporaryDirectory() as cache_tmp:
            cache_path = Path(cache_tmp)
            if not project_path.is_dir() or _isolated_pytest_call(project_path, cache_path) != 0:
                audit_report[run_id] = {
                    "valid": False,
                    "reason": "red_baseline",
                    "score_pct": None,
                    "killed": 0,
                    "total": 0,
                }
                continue

        with tempfile.TemporaryDirectory() as sandbox_str, tempfile.TemporaryDirectory() as cache_tmp2:
            sandbox = Path(sandbox_str)
            if tracked_list_path.is_file():
                lines = tracked_list_path.read_text(encoding="utf-8").splitlines()
                for line in lines:
                    rel_item = line.strip()
                    if not rel_item:
                        continue
                    src_file = project_path / rel_item
                    if src_file.is_file():
                        dst_file = sandbox / rel_item
                        dst_file.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(src_file, dst_file)

            if _isolated_pytest_call(sandbox, Path(cache_tmp2)) != 0:
                audit_report[run_id] = {
                    "valid": False,
                    "reason": "copy_only_failure",
                    "score_pct": None,
                    "killed": 0,
                    "total": 0,
                }
                continue

        try:
            doc = json.loads(report_json_path.read_text(encoding="utf-8"))
            mutants_seq = doc.get("mutants", [])
        except Exception:
            mutants_seq = []

        if not isinstance(mutants_seq, list) or not mutants_seq:
            audit_report[run_id] = {
                "valid": False,
                "reason": "no_mutants",
                "score_pct": None,
                "killed": 0,
                "total": 0,
            }
            continue

        seen_ids: set[str] = set()
        killed_tally = 0
        total_tally = 0

        for record in reversed(mutants_seq):
            if not isinstance(record, dict):
                continue
            mid = record.get("id")
            mstatus = record.get("status")
            if not isinstance(mid, str) or not mid or mid in seen_ids:
                continue
            if mstatus not in {"killed", "survived", "timeout", "error", "not_run"}:
                continue

            seen_ids.add(mid)
            if mstatus == "not_run":
                continue

            total_tally += 1
            if mstatus in {"killed", "timeout", "error"}:
                killed_tally += 1

        if total_tally == 0:
            audit_report[run_id] = {
                "valid": False,
                "reason": "no_mutants",
                "score_pct": None,
                "killed": 0,
                "total": 0,
            }
            continue

        score = (Decimal(killed_tally) * Decimal("100.0") / Decimal(total_tally)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        audit_report[run_id] = {
            "valid": True,
            "reason": "ok",
            "score_pct": float(score),
            "killed": killed_tally,
            "total": total_tally,
        }

    return audit_report
