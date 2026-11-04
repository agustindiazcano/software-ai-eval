"""Clean-room reproduction check: zero on a good ZIP, nonzero on a broken one."""

import json
import zipfile
from pathlib import Path

import pytest

import run_eval
from scripts import repro_check, summarize
from tests.conftest import write

SECRET = "gh" + "p_" + "A" * 36


@pytest.fixture
def repo(toy_root):
    """The toy repo plus the files a shipped ZIP needs: README, pins, harness stub, manifest and tables."""
    write(toy_root / "README.md", "# toy\n")
    write(toy_root / "requirements.txt", "pytest==8.0.0\n")
    write(toy_root / "run_eval.py", "# harness stub\n")
    manifest = run_eval.compute_manifest(toy_root)
    (toy_root / "results").mkdir(exist_ok=True)
    (toy_root / "results" / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    summary = summarize.build_summary([], root=toy_root)
    (toy_root / "results" / "SUMMARY.md").write_text(summary, encoding="utf-8")
    return toy_root


def make_zip(root: Path, out: Path, skip=(), extra=None) -> Path:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and rel not in skip and "__pycache__" not in rel:
                z.write(path, rel)
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return out


def run(zip_path, tmp_path):
    return repro_check.run_checks(zip_path, tmp_path / "work")


def failed(results):
    return {r.name for r in results if not r.passed}


def test_good_zip_passes_every_check(repo, tmp_path):
    results = run(make_zip(repo, tmp_path / "good.zip"), tmp_path)
    assert failed(results) == set()
    assert {"integrity", "required_files", "manifest", "package_rules", "summary"} <= {r.name for r in results}


def test_missing_required_file_fails(repo, tmp_path):
    results = run(make_zip(repo, tmp_path / "z.zip", skip={"requirements.txt"}), tmp_path)
    assert "required_files" in failed(results)
    assert "requirements.txt" in next(r for r in results if r.name == "required_files").detail


def test_changed_grader_fails_the_manifest_and_names_the_task(repo, tmp_path):
    grader = repo / "graders" / "toy" / "echo.py"
    tampered = grader.read_text(encoding="utf-8") + "\n# changed after the freeze\n"
    results = run(make_zip(repo, tmp_path / "z.zip", skip={"graders/toy/echo.py"}, extra={"graders/toy/echo.py": tampered}), tmp_path)
    assert "manifest" in failed(results)
    assert "toy/echo" in next(r for r in results if r.name == "manifest").detail


def test_planted_secret_fails_package_rules(repo, tmp_path):
    results = run(make_zip(repo, tmp_path / "z.zip", extra={"docs/notes.md": f"token = '{SECRET}'\n"}), tmp_path)
    assert "package_rules" in failed(results)
    assert "secret" in next(r for r in results if r.name == "package_rules").detail


def test_video_file_fails_package_rules(repo, tmp_path):
    results = run(make_zip(repo, tmp_path / "z.zip", extra={"demo.mp4": "not really a video"}), tmp_path)
    assert "package_rules" in failed(results)


def test_changed_summary_fails(repo, tmp_path):
    results = run(make_zip(repo, tmp_path / "z.zip", skip={"results/SUMMARY.md"}, extra={"results/SUMMARY.md": "edited by hand\n"}), tmp_path)
    assert "summary" in failed(results)


def test_missing_manifest_fails(repo, tmp_path):
    results = run(make_zip(repo, tmp_path / "z.zip", skip={"results/manifest.json"}), tmp_path)
    assert {"required_files"} <= failed(results)


def test_corrupt_zip_fails_integrity_and_stops(repo, tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"this is not a zip file")
    results = run(bad, tmp_path)
    assert [r.name for r in results] == ["integrity"] and not results[0].passed


def test_path_traversal_entry_is_rejected(repo, tmp_path):
    results = run(make_zip(repo, tmp_path / "z.zip", extra={"../evil.txt": "x"}), tmp_path)
    assert "integrity" in failed(results)
    assert not (tmp_path / "evil.txt").exists()


def test_main_exit_codes_and_table(repo, tmp_path, capsys):
    good = make_zip(repo, tmp_path / "good.zip")
    assert repro_check.main([str(good), "--work", str(tmp_path / "w1")]) == 0
    out = capsys.readouterr().out
    assert "PASS" in out and "manifest" in out
    bad = make_zip(repo, tmp_path / "bad.zip", skip={"README.md"})
    assert repro_check.main([str(bad), "--work", str(tmp_path / "w2")]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_work_dir_is_cleared_between_runs(repo, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "stale.txt").write_text("old", encoding="utf-8")
    run(make_zip(repo, tmp_path / "z.zip"), tmp_path)
    assert not (work / "stale.txt").exists()


class Recorder:
    def __init__(self, fail_on=None):
        self.calls, self.fail_on = [], fail_on

    def __call__(self, cmd, cwd):
        self.calls.append(" ".join(str(c) for c in cmd))
        return 1 if self.fail_on and self.fail_on in self.calls[-1] else 0


def test_full_mode_runs_install_tests_and_regrade_in_order(repo, tmp_path):
    (repo / "results").joinpath("run1.jsonl").write_text("", encoding="utf-8")
    root = tmp_path / "ex"
    root.mkdir()
    for p in repo.rglob("*"):
        if p.is_file():
            target = root / p.relative_to(repo)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(p.read_bytes())
    rec = Recorder()
    results = repro_check.run_full(root, rec, venv_dir=tmp_path / "venv")
    assert failed(results) == set()

    def first(marker):
        return next(i for i, c in enumerate(rec.calls) if marker in c)

    assert first(" -m venv") < first("pip install") < first(" -m pytest") < first("--regrade")
    joined = "\n".join(rec.calls)
    assert "requirements.txt" in joined and "run1.jsonl" in joined


def test_full_mode_reports_a_failing_step(repo, tmp_path):
    root = tmp_path / "ex"
    root.mkdir()
    (root / "requirements.txt").write_text("x==1\n", encoding="utf-8")
    results = repro_check.run_full(root, Recorder(fail_on=" -m pytest"), venv_dir=tmp_path / "venv")
    assert "tests" in failed(results)
