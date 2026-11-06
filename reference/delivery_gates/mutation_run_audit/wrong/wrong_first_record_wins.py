from decimal import Decimal, ROUND_HALF_UP
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def _run_pytest(cwd: Path) -> int:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(cwd),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode


def audit_mutation_runs(runs_dir: str) -> dict[str, dict]:
    base_path = Path(runs_dir)
    results: dict[str, dict] = {}

    for run_dir in sorted((p for p in base_path.iterdir() if p.is_dir()), key=lambda p: p.name):
        project_dir = run_dir / "project"
        tracked_file = run_dir / "tracked_files.txt"

        if not project_dir.is_dir() or _run_pytest(project_dir) != 0:
            results[run_dir.name] = {
                "valid": False, "reason": "red_baseline", "score_pct": None, "killed": 0, "total": 0
            }
            continue

        with tempfile.TemporaryDirectory() as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            if tracked_file.is_file():
                for line in tracked_file.read_text(encoding="utf-8").splitlines():
                    rel = line.strip()
                    if rel and (project_dir / rel).is_file():
                        dst = tmp_dir / rel
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(project_dir / rel, dst)

            if _run_pytest(tmp_dir) != 0:
                results[run_dir.name] = {
                    "valid": False, "reason": "copy_only_failure", "score_pct": None, "killed": 0, "total": 0
                }
                continue

        report_data = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
        mutants = report_data.get("mutants", [])
        if not mutants:
            results[run_dir.name] = {
                "valid": False, "reason": "no_mutants", "score_pct": None, "killed": 0, "total": 0
            }
            continue

        # ERROR: First record wins en lugar de Last record wins
        deduped: dict[str, str] = {}
        for m in mutants:
            if m["id"] not in deduped:
                deduped[m["id"]] = m["status"]

        active = [s for s in deduped.values() if s != "not_run"]
        if not active:
            results[run_dir.name] = {
                "valid": False, "reason": "no_mutants", "score_pct": None, "killed": 0, "total": 0
            }
            continue

        total = len(active)
        killed = sum(1 for s in active if s in {"killed", "timeout", "error"})
        pct = (Decimal(killed * 100) / Decimal(total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        results[run_dir.name] = {
            "valid": True, "reason": "ok", "score_pct": float(pct), "killed": killed, "total": total
        }

    return results
