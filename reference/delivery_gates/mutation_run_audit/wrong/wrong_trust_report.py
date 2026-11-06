from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path


def audit_mutation_runs(runs_dir: str) -> dict[str, dict]:
    base_path = Path(runs_dir)
    results: dict[str, dict] = {}

    for run_dir in sorted((p for p in base_path.iterdir() if p.is_dir()), key=lambda p: p.name):
        report_file = run_dir / "report.json"
        if not report_file.is_file():
            results[run_dir.name] = {
                "valid": False, "reason": "no_mutants", "score_pct": None, "killed": 0, "total": 0
            }
            continue

        data = json.loads(report_file.read_text(encoding="utf-8"))
        baseline = data.get("baseline", {})

        # ERROR: Confía ciegamente en los claims de report.json sin correr pytest
        if baseline.get("exit_code_in_place", 1) != 0:
            results[run_dir.name] = {
                "valid": False, "reason": "red_baseline", "score_pct": None, "killed": 0, "total": 0
            }
            continue

        if baseline.get("exit_code_in_copy", 1) != 0:
            results[run_dir.name] = {
                "valid": False, "reason": "copy_only_failure", "score_pct": None, "killed": 0, "total": 0
            }
            continue

        mutants = data.get("mutants", [])
        if not mutants:
            results[run_dir.name] = {
                "valid": False, "reason": "no_mutants", "score_pct": None, "killed": 0, "total": 0
            }
            continue

        deduped = {m["id"]: m["status"] for m in mutants if "id" in m and "status" in m}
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
