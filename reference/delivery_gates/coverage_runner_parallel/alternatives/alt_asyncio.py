from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
import tempfile
import uuid
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any


def _quantize_pct(covered: int, total: int) -> float:
    if total == 0:
        return 100.0
    val = (Decimal(covered) * Decimal(100)) / Decimal(total)
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _resolve_cov_target(repo_path: Path, target: str) -> str:
    stem = Path(target).stem
    mod = stem[5:] if stem.startswith("test_") else stem
    for candidate in (repo_path / "src" / f"{mod}.py", repo_path / f"{mod}.py"):
        if candidate.exists():
            rel = candidate.relative_to(repo_path)
            return rel.with_suffix("").as_posix().replace("/", ".")
    return "."


async def _async_worker(
    sem: asyncio.Semaphore,
    repo_path: Path,
    target: str,
    timeout: float,
) -> tuple[str, dict[str, Any]]:
    async with sem:
        with tempfile.TemporaryDirectory(prefix="async_cov_") as tmp:
            tmp_path = Path(tmp)
            uid = uuid.uuid4().hex
            cov_db = tmp_path / f".coverage.{uid}"
            cov_json = tmp_path / f"cov_{uid}.json"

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
            env["COVERAGE_FILE"] = str(cov_db)
            env["PYTHONPATH"] = str(repo_path)
            env["PYTHONDONTWRITEBYTECODE"] = "1"

            cov_arg = _resolve_cov_target(repo_path, target)
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "pytest",
                target,
                f"--cov={cov_arg}",
                f"--cov-report=json:{cov_json}",
                "-q",
                cwd=str(repo_path),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            try:
                await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
                return target, {
                    "status": "TIMEOUT",
                    "covered_lines": 0,
                    "missing_lines": 0,
                    "total_statements": 0,
                    "percent_covered": 0.0,
                    "_valid": False,
                }

            rc = proc.returncode
            if rc == 2:
                return target, {
                    "status": "COLLECTION_ERROR",
                    "covered_lines": 0,
                    "missing_lines": 0,
                    "total_statements": 0,
                    "percent_covered": 0.0,
                    "_valid": False,
                }
            if rc == 5:
                return target, {
                    "status": "NO_TESTS_COLLECTED",
                    "covered_lines": 0,
                    "missing_lines": 0,
                    "total_statements": 0,
                    "percent_covered": 0.0,
                    "_valid": False,
                }

            if not cov_json.exists():
                return target, {
                    "status": "MISSING_COVERAGE_DATA",
                    "covered_lines": 0,
                    "missing_lines": 0,
                    "total_statements": 0,
                    "percent_covered": 0.0,
                    "_valid": False,
                }

            try:
                payload = json.loads(cov_json.read_text(encoding="utf-8"))
                totals = payload["totals"]
                cov = int(totals["covered_lines"])
                miss = int(totals["missing_lines"])
                stmts = int(totals.get("num_statements", cov + miss))
            except (OSError, KeyError, ValueError, TypeError, json.JSONDecodeError):
                return target, {
                    "status": "MISSING_COVERAGE_DATA",
                    "covered_lines": 0,
                    "missing_lines": 0,
                    "total_statements": 0,
                    "percent_covered": 0.0,
                    "_valid": False,
                }

            status = "PASSED" if rc == 0 else ("FAILED" if rc == 1 else "MISSING_COVERAGE_DATA")
            return target, {
                "status": status,
                "covered_lines": cov,
                "missing_lines": miss,
                "total_statements": stmts,
                "percent_covered": _quantize_pct(cov, stmts),
                "_valid": status in ("PASSED", "FAILED"),
            }


async def _orchestrate(
    repo_path: Path,
    targets: list[str],
    max_workers: int,
    timeout: float,
) -> list[tuple[str, dict[str, Any]]]:
    sem = asyncio.Semaphore(max(1, int(max_workers)))
    tasks = [_async_worker(sem, repo_path, t, timeout) for t in targets]
    return list(await asyncio.gather(*tasks))


def run_parallel_coverage(
    repo_dir: str,
    targets: list[str],
    max_workers: int = 4,
    timeout_per_target: float = 30.0,
) -> dict[str, Any]:
    if not repo_dir or not isinstance(repo_dir, str):
        return {"status": "ERROR", "error": "invalid_repo_dir"}
    repo_path = Path(repo_dir)
    if not repo_path.exists() or not repo_path.is_dir():
        return {"status": "ERROR", "error": "invalid_repo_dir"}

    resolved_repo = repo_path.resolve()
    for target in targets:
        if ".." in Path(target).parts or target.startswith("/") or target.startswith("\\"):
            return {"status": "ERROR", "error": "path_traversal_detected"}
        try:
            (resolved_repo / target).resolve().relative_to(resolved_repo)
        except ValueError:
            return {"status": "ERROR", "error": "path_traversal_detected"}

    if not targets:
        return {"status": "ERROR", "error": "empty_targets"}

    pairs = asyncio.run(_orchestrate(resolved_repo, targets, max_workers, timeout_per_target))

    target_results: dict[str, dict[str, Any]] = {}
    passed = 0
    failed = 0
    c_cov = 0
    c_miss = 0
    c_tot = 0

    for tgt, data in pairs:
        valid = data.pop("_valid", False)
        target_results[tgt] = data
        if data["status"] == "PASSED":
            passed += 1
        else:
            failed += 1
        if valid:
            c_cov += data["covered_lines"]
            c_miss += data["missing_lines"]
            c_tot += data["total_statements"]

    if passed == len(targets):
        g_status = "SUCCESS"
    elif passed > 0:
        g_status = "PARTIAL_FAILURE"
    else:
        g_status = "FAILED"

    return {
        "status": g_status,
        "target_results": target_results,
        "summary": {
            "total_targets": len(targets),
            "passed_targets": passed,
            "failed_targets": failed,
            "combined_covered_lines": c_cov,
            "combined_missing_lines": c_miss,
            "combined_total_statements": c_tot,
            "combined_percent_covered": _quantize_pct(c_cov, c_tot),
        },
    }
