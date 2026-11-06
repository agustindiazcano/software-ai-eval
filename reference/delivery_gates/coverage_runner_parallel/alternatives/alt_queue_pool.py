from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import uuid
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any


def _round_half_up(covered: int, total: int) -> float:
    if total == 0:
        return 100.0
    raw = (Decimal(covered) * Decimal(100)) / Decimal(total)
    return float(raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _validate_inputs(repo_dir: str, targets: list[str]) -> tuple[Path | None, dict[str, Any] | None]:
    if not repo_dir or not isinstance(repo_dir, str):
        return None, {"status": "ERROR", "error": "invalid_repo_dir"}
    repo_path = Path(repo_dir)
    if not repo_path.exists() or not repo_path.is_dir():
        return None, {"status": "ERROR", "error": "invalid_repo_dir"}
    resolved_repo = repo_path.resolve()
    for target in targets:
        norm_parts = Path(target).parts
        if ".." in norm_parts or target.startswith("/") or target.startswith("\\"):
            return None, {"status": "ERROR", "error": "path_traversal_detected"}
        try:
            target_path = (resolved_repo / target).resolve()
            target_path.relative_to(resolved_repo)
        except ValueError:
            return None, {"status": "ERROR", "error": "path_traversal_detected"}
    if not targets:
        return None, {"status": "ERROR", "error": "empty_targets"}
    return resolved_repo, None


def _infer_cov_arg(repo_path: Path, target: str) -> str:
    stem = Path(target).stem
    module_name = stem[5:] if stem.startswith("test_") else stem
    for candidate in (repo_path / "src" / f"{module_name}.py", repo_path / f"{module_name}.py"):
        if candidate.exists():
            rel = candidate.relative_to(repo_path)
            return rel.with_suffix("").as_posix().replace("/", ".")
    return "."


def _run_single_target(
    repo_path: Path,
    target: str,
    timeout_per_target: float,
) -> tuple[str, dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="cov_queue_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        worker_uid = uuid.uuid4().hex
        cov_file = tmp_path / f".coverage.{worker_uid}"
        json_report = tmp_path / f"coverage_{worker_uid}.json"

        env = {
            k: v
            for k, v in os.environ.items()
            if k in {
                "PATH",
                "SYSTEMROOT",
                "HOME",
                "LD_LIBRARY_PATH",
                "LANG",
                "LC_ALL",
                "TEMP",
                "TMP",
                "TMPDIR",
                "VIRTUAL_ENV",
            }
        }
        env.setdefault("HOME", str(tmp_path))
        env["COVERAGE_FILE"] = str(cov_file)
        env["PYTHONPATH"] = str(repo_path)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        cov_source = _infer_cov_arg(repo_path, target)
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            target,
            f"--cov={cov_source}",
            f"--cov-report=json:{json_report}",
            "-q",
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(repo_path),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout_per_target,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return target, {
                "status": "TIMEOUT",
                "covered_lines": 0,
                "missing_lines": 0,
                "total_statements": 0,
                "percent_covered": 0.0,
                "has_valid_coverage": False,
            }

        exit_code = proc.returncode
        if exit_code == 2:
            return target, {
                "status": "COLLECTION_ERROR",
                "covered_lines": 0,
                "missing_lines": 0,
                "total_statements": 0,
                "percent_covered": 0.0,
                "has_valid_coverage": False,
            }
        if exit_code == 5:
            return target, {
                "status": "NO_TESTS_COLLECTED",
                "covered_lines": 0,
                "missing_lines": 0,
                "total_statements": 0,
                "percent_covered": 0.0,
                "has_valid_coverage": False,
            }
        if not json_report.exists():
            return target, {
                "status": "MISSING_COVERAGE_DATA",
                "covered_lines": 0,
                "missing_lines": 0,
                "total_statements": 0,
                "percent_covered": 0.0,
                "has_valid_coverage": False,
            }

        try:
            raw_data = json.loads(json_report.read_text(encoding="utf-8"))
            totals = raw_data["totals"]
            covered = int(totals["covered_lines"])
            missing = int(totals["missing_lines"])
            total_stmts = int(totals.get("num_statements", covered + missing))
        except Exception:
            return target, {
                "status": "MISSING_COVERAGE_DATA",
                "covered_lines": 0,
                "missing_lines": 0,
                "total_statements": 0,
                "percent_covered": 0.0,
                "has_valid_coverage": False,
            }

        pct = _round_half_up(covered, total_stmts)
        status = "PASSED" if exit_code == 0 else ("FAILED" if exit_code == 1 else "MISSING_COVERAGE_DATA")
        return target, {
            "status": status,
            "covered_lines": covered,
            "missing_lines": missing,
            "total_statements": total_stmts,
            "percent_covered": pct,
            "has_valid_coverage": status in ("PASSED", "FAILED"),
        }


def run_parallel_coverage(
    repo_dir: str,
    targets: list[str],
    max_workers: int = 4,
    timeout_per_target: float = 30.0,
) -> dict[str, Any]:
    resolved_repo, err = _validate_inputs(repo_dir, targets)
    if err is not None or resolved_repo is None:
        return err

    work_queue: queue.Queue[str] = queue.Queue()
    for tgt in targets:
        work_queue.put(tgt)

    results_map: dict[str, dict[str, Any]] = {}
    lock = threading.Lock()

    def worker_loop() -> None:
        while True:
            try:
                tgt = work_queue.get_nowait()
            except queue.Empty:
                break
            res = _run_single_target(resolved_repo, tgt, timeout_per_target)
            with lock:
                results_map[res[0]] = res[1]
            work_queue.task_done()

    threads = []
    worker_count = min(max(1, int(max_workers)), max(1, len(targets)))
    for _ in range(worker_count):
        t = threading.Thread(target=worker_loop)
        t.start()
        threads.append(t)

    for t in threads:
        t.join()

    ordered_results = {}
    passed_targets = failed_targets = combined_covered = combined_missing = combined_total = 0
    for tgt in targets:
        res = results_map[tgt].copy()
        has_cov = res.pop("has_valid_coverage", False)
        ordered_results[tgt] = res
        if res["status"] == "PASSED":
            passed_targets += 1
        else:
            failed_targets += 1
        if has_cov:
            combined_covered += res["covered_lines"]
            combined_missing += res["missing_lines"]
            combined_total += res["total_statements"]

    combined_pct = _round_half_up(combined_covered, combined_total)
    if passed_targets == len(targets):
        global_status = "SUCCESS"
    elif passed_targets > 0:
        global_status = "PARTIAL_FAILURE"
    else:
        global_status = "FAILED"

    return {
        "status": global_status,
        "target_results": ordered_results,
        "summary": {
            "total_targets": len(targets),
            "passed_targets": passed_targets,
            "failed_targets": failed_targets,
            "combined_covered_lines": combined_covered,
            "combined_missing_lines": combined_missing,
            "combined_total_statements": combined_total,
            "combined_percent_covered": combined_pct,
        },
    }
