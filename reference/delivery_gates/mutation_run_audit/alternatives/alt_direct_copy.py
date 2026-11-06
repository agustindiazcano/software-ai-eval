from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


@dataclass(frozen=True, slots=True)
class AuditOutcome:
    valid: bool
    reason: str
    score_pct: float | None = None
    killed: int = 0
    total: int = 0

    def as_dict(self) -> dict[str, bool | str | float | int | None]:
        return {
            "valid": self.valid,
            "reason": self.reason,
            "score_pct": self.score_pct,
            "killed": self.killed,
            "total": self.total,
        }


def _iter_tracked_paths(tracked_txt: Path) -> Iterator[Path]:
    if not tracked_txt.exists():
        return
    with tracked_txt.open("r", encoding="utf-8") as fh:
        for line in fh:
            cleaned = line.strip()
            if cleaned and not cleaned.startswith("#"):
                rel = Path(cleaned)
                if not rel.is_absolute() and ".." not in rel.parts:
                    yield rel


def _materialize_tree(src_root: Path, dst_root: Path, rel_paths: Iterable[Path]) -> None:
    for rel in rel_paths:
        source_file = src_root / rel
        if source_file.is_file():
            target_file = dst_root / rel
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_bytes(source_file.read_bytes())


def _exec_pytest_quiet(target_dir: Path) -> bool:
    clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
    res = subprocess.run(
        (sys.executable, "-m", "pytest", "-q"),
        cwd=target_dir,
        env=clean_env,
        capture_output=True,
    )
    return res.returncode == 0


def _evaluate_mutants(report_path: Path) -> AuditOutcome:
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        raw_list = payload["mutants"]
        if not isinstance(raw_list, list) or len(raw_list) == 0:
            return AuditOutcome(False, "no_mutants")
    except Exception:
        return AuditOutcome(False, "no_mutants")

    allowed = {"killed", "survived", "timeout", "error", "not_run"}
    latest_by_id = {
        item["id"]: item["status"]
        for item in raw_list
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and item["id"]
        and item.get("status") in allowed
    }

    effective = [status for status in latest_by_id.values() if status != "not_run"]
    if not effective:
        return AuditOutcome(False, "no_mutants")

    total_count = len(effective)
    killed_count = sum(status in {"killed", "timeout", "error"} for status in effective)

    pct = (Decimal(killed_count * 100) / Decimal(total_count)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return AuditOutcome(True, "ok", float(pct), killed_count, total_count)


def _process_run(run_folder: Path) -> dict:
    proj = run_folder / "project"
    if not proj.is_dir() or not _exec_pytest_quiet(proj):
        return AuditOutcome(False, "red_baseline").as_dict()

    with tempfile.TemporaryDirectory() as isolated_root:
        _materialize_tree(
            proj,
            Path(isolated_root),
            _iter_tracked_paths(run_folder / "tracked_files.txt"),
        )
        if not _exec_pytest_quiet(Path(isolated_root)):
            return AuditOutcome(False, "copy_only_failure").as_dict()

    return _evaluate_mutants(run_folder / "report.json").as_dict()


def audit_mutation_runs(runs_dir: str) -> dict[str, dict]:
    root = Path(runs_dir)
    return {
        folder.name: _process_run(folder)
        for folder in sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name)
    }
