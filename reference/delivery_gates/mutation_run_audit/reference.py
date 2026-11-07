import json
import os
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

KILLED_STATUSES = frozenset({"killed", "timeout", "error"})
VALID_STATUSES = frozenset({"killed", "timeout", "error", "survived", "not_run"})


def _invalid_result(reason: str) -> dict[str, Any]:
    return {
        "valid": False,
        "reason": reason,
        "score_pct": None,
        "killed": 0,
        "total": 0,
    }


def _run_pytest(cwd: Path) -> int:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(cwd),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return proc.returncode


def _copy_tracked_files(project_dir: Path, tracked_file: Path, dest_dir: Path) -> None:
    if not tracked_file.is_file():
        return

    project_root = project_dir.resolve()
    dest_root = dest_dir.resolve()

    for raw_line in tracked_file.read_text(encoding="utf-8").splitlines():
        rel_str = raw_line.strip()
        if not rel_str or rel_str.startswith("#"):
            continue

        rel_path = Path(rel_str)
        if rel_path.is_absolute() or ".." in rel_path.parts:
            continue

        src_path = (project_root / rel_path).resolve()
        dst_path = (dest_root / rel_path).resolve()

        if not src_path.is_relative_to(project_root) or not dst_path.is_relative_to(dest_root):
            continue

        if src_path.is_file():
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)


def _audit_single_run(run_dir: Path) -> dict[str, Any]:
    project_dir = run_dir / "project"
    tracked_file = run_dir / "tracked_files.txt"
    report_file = run_dir / "report.json"

    # 1. Chequeo 1: Baseline In-Place
    if not project_dir.is_dir() or _run_pytest(project_dir) != 0:
        return _invalid_result("red_baseline")

    # 2. Chequeo 2: Baseline en Copia Aislada
    with tempfile.TemporaryDirectory() as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        _copy_tracked_files(project_dir, tracked_file, tmp_dir)
        if _run_pytest(tmp_dir) != 0:
            return _invalid_result("copy_only_failure")

    # 3. Chequeo 3: Detección de Mutantes
    if not report_file.is_file():
        return _invalid_result("no_mutants")

    try:
        report_data = json.loads(report_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _invalid_result("no_mutants")

    if not isinstance(report_data, dict):
        return _invalid_result("no_mutants")

    mutants = report_data.get("mutants")
    if not isinstance(mutants, list) or not mutants:
        return _invalid_result("no_mutants")

    # 4. Chequeo 4: Deduplicación (last record wins) y Clasificación
    deduped_mutants: dict[str, str] = {}
    for entry in mutants:
        if not isinstance(entry, dict):
            continue
        m_id = entry.get("id")
        status = entry.get("status")
        if isinstance(m_id, str) and m_id and status in VALID_STATUSES:
            deduped_mutants[m_id] = status

    if not deduped_mutants:
        return _invalid_result("no_mutants")

    active_statuses = [st for st in deduped_mutants.values() if st != "not_run"]
    total = len(active_statuses)
    if total == 0:
        return _invalid_result("no_mutants")

    killed = sum(1 for st in active_statuses if st in KILLED_STATUSES)

    # 5. Chequeo 5: Cálculo de Mutation Score con Redondeo Half-Up
    raw_pct = (Decimal(killed) * Decimal(100)) / Decimal(total)
    rounded_pct = raw_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "valid": True,
        "reason": "ok",
        "score_pct": float(rounded_pct),
        "killed": killed,
        "total": total,
    }


def audit_mutation_runs(runs_dir: str) -> dict[str, dict]:
    base_path = Path(runs_dir)
    if not base_path.is_dir():
        return {}

    results: dict[str, dict] = {}
    run_subdirs = sorted(
        (p for p in base_path.iterdir() if p.is_dir()),
        key=lambda p: p.name,
    )

    for run_dir in run_subdirs:
        results[run_dir.name] = _audit_single_run(run_dir)

    return results
