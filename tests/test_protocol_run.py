"""Run-protocol behavior of the harness, tested with a scripted fake provider. No API is ever called."""

import json
import subprocess
from pathlib import Path

import pytest

import run_eval
from tests.conftest import REFERENCE, WRONG, make_task, write

KEY = "FIXTURE_NOT_A_REAL_KEY_12345"


class Transient(Exception):
    status_code = 429


class Scripted(run_eval.Provider):
    """Consumes `script` entries in call order. None = default reference answer."""

    required_env = ("FAKE_KEY",)
    script: list = []
    calls = 0

    def complete(self, prompt):
        n = type(self).calls
        type(self).calls += 1
        item = type(self).script[n] if n < len(type(self).script) else None
        if isinstance(item, Exception):
            raise item
        return item or run_eval.Completion(REFERENCE, 100, 50, stop_reason="end_turn")


@pytest.fixture(autouse=True)
def scripted(monkeypatch):
    Scripted.script, Scripted.calls = [], 0
    monkeypatch.setitem(run_eval.PROVIDERS, "fake_api", Scripted)
    monkeypatch.setenv("FAKE_KEY", KEY)
    monkeypatch.delenv("EVAL_STRICT", raising=False)
    monkeypatch.delenv("CI", raising=False)
    sleeps = []
    monkeypatch.setattr(run_eval, "SLEEP", sleeps.append)
    return sleeps


def run(root, *args):
    return run_eval.main(["--root", str(root), "--run-id", "t1", *args])


def rows(root, rel="results/t1.jsonl"):
    return [json.loads(l) for l in (root / rel).read_text().splitlines()]


def one_trial(root, *extra):
    return run(root, "--domain", "toy", "--task", "echo", "--limit-trials", "1", "--confirm", *extra)


# ----------------------------------------------------------------- artifacts


def test_dry_run_output_never_lands_under_results(toy_root):
    assert run(toy_root, "--dry-run", "--domain", "toy") == 0
    assert not (toy_root / "results" / "t1.jsonl").exists()
    r = rows(toy_root, ".dry_run/results/t1.jsonl")
    assert r and all(x["fake"] is True for x in r)
    assert (toy_root / ".dry_run" / "transcripts" / "dry-run-reference" / "toy" / "echo" / "trial_1.txt").exists()


def test_transcript_path_has_domain_and_records_reason_and_grader_version(toy_root):
    assert one_trial(toy_root) == 0
    row = rows(toy_root)[0]
    path = toy_root / "transcripts" / "fake-a" / "toy" / "echo" / "trial_1.txt"
    text = path.read_text()
    assert "reason: ok" in text and f"grader_version: {row['grader_version']}" in text
    assert "=== RAW OUTPUT ===" in text and row["transcript"] == "fake-a/toy/echo/trial_1.txt"


def test_row_records_the_protocol_fields(toy_root):
    one_trial(toy_root)
    row = rows(toy_root)[0]
    for key in ("provider", "model_id", "settings", "date", "harness_commit", "manifest_hash", "grader_version",
                "stop_reason", "status", "reason", "retries", "model", "run_id"):
        assert key in row, key
    assert len(row["grader_version"]) == 64
    assert row["settings"]["temperature"] is not None and "max_tokens" in row["settings"]
    assert row["stop_reason"] == "end_turn" and row["retries"] == 0


def test_settings_that_cannot_be_controlled_are_recorded_as_such(toy_root):
    cfg = toy_root / "config" / "models.toml"
    cfg.write_text(cfg.read_text().replace('trials = 3\n\n[[model]]\nlabel = "disabled-one"', 'trials = 3\nnot_controllable = ["top_p", "temperature"]\n\n[[model]]\nlabel = "disabled-one"', 1))
    one_trial(toy_root)
    s = rows(toy_root)[0]["settings"]
    assert s["top_p"] == "not controllable" and s["temperature"] == "not controllable"


def test_grader_version_changes_with_grader_but_not_with_notes(toy_root):
    task = run_eval.discover_tasks(toy_root)[0]
    v1 = run_eval.grader_version(task)
    (toy_root / "tasks" / task.domain / task.name / "NOTES.md").write_text("changed notes")
    assert run_eval.grader_version(task) == v1
    g = task.grader_path
    g.write_text(g.read_text() + "\n# changed\n")
    assert run_eval.grader_version(task) != v1


# ------------------------------------------------------------------ truncation


def test_truncated_trial_is_a_failure_with_its_own_verdict(toy_root, capsys):
    Scripted.script = [None, run_eval.Completion(REFERENCE, 100, 99, stop_reason="max_tokens")]
    assert one_trial(toy_root) == 0
    row = rows(toy_root)[0]
    assert row["reason"] == "truncated" and row["passed"] is False and row["status"] == "ok" and row["truncated"] is True
    assert "truncated" in capsys.readouterr().out.lower()


@pytest.mark.parametrize(
    "provider,stop,expected",
    [("anthropic", "max_tokens", True), ("anthropic", "end_turn", False), ("openai", "length", True),
     ("openai", "stop", False), ("vertex_gemini", "MAX_TOKENS", True), ("vertex_gemini", "STOP", False),
     ("vertex_claude", "max_tokens", True), ("meta_muse", "length", True), ("anthropic", None, False)],
)
def test_truncation_is_read_from_the_stop_reason(provider, stop, expected):
    assert run_eval.is_truncated(provider, stop) is expected


# --------------------------------------------------- infrastructure errors / retries


def test_transient_errors_are_retried_without_consuming_the_trial(toy_root, scripted):
    Scripted.script = [None, Transient("rate limited"), Transient("rate limited"), None]
    assert one_trial(toy_root) == 0
    r = rows(toy_root)
    assert len(r) == 1 and r[0]["status"] == "ok" and r[0]["retries"] == 2
    assert scripted == [1, 2]  # exponential backoff


def test_persistent_transient_errors_become_infra_error(toy_root, scripted):
    Scripted.script = [None] + [Transient("rate limited")] * 4
    assert one_trial(toy_root) == 0
    row = rows(toy_root)[0]
    assert row["status"] == "infra_error" and row["retries"] == 3 and row["passed"] is False
    assert Scripted.calls == 5  # probe + first try + 3 retries


def test_request_errors_are_not_retried(toy_root):
    Scripted.script = [None, ValueError("bad request")]
    one_trial(toy_root)
    row = rows(toy_root)[0]
    assert row["status"] == "infra_error" and row["retries"] == 0 and Scripted.calls == 2


@pytest.mark.parametrize("code,expected", [(408, True), (429, True), (500, True), (503, True), (400, False), (401, False), (404, False)])
def test_transient_classification_by_status_code(code, expected):
    exc = Exception("x")
    exc.status_code = code
    assert run_eval.is_transient(exc) is expected


def test_timeouts_and_connection_errors_are_transient():
    assert run_eval.is_transient(TimeoutError()) and run_eval.is_transient(ConnectionError())
    assert not run_eval.is_transient(ValueError())


def test_keys_are_redacted_from_errors_and_transcripts(toy_root):
    Scripted.script = [None, ValueError(f"bad request for key {KEY}")]
    one_trial(toy_root)
    row = rows(toy_root)[0]
    assert KEY not in json.dumps(row) and "[REDACTED]" in row["error"]
    text = (toy_root / "transcripts" / "fake-a" / "toy" / "echo" / "trial_1.txt").read_text()
    assert KEY not in text and "[REDACTED]" in text


# ------------------------------------------------------------- same N, pilot


def test_every_model_must_run_the_same_number_of_trials(toy_root, capsys):
    cfg = toy_root / "config" / "models.toml"
    cfg.write_text(cfg.read_text() + '\n[[model]]\nlabel = "fake-b"\nenabled = true\nprovider = "fake_api"\nmodel_id = "fake-model-2"\ntrials = 2\n')
    assert run(toy_root, "--domain", "toy", "--confirm") == 2
    assert "same number of trials" in capsys.readouterr().out
    assert run(toy_root, "--domain", "toy", "--task", "echo", "--limit-trials", "1", "--confirm") == 0


def test_pilot_writes_to_its_own_folder_one_trial_of_the_top_three_tasks(toy_root):
    for name, total in (("e3", 6), ("e4", 4)):
        make_task(toy_root, "toy", name)
        meta = toy_root / "tasks" / "toy" / name / "metadata.json"
        data = json.loads(meta.read_text())
        data["prerun_score"] = {"total": total}
        meta.write_text(json.dumps(data))
    for name, total in (("echo", 1), ("echo2", 2)):
        meta = toy_root / "tasks" / "toy" / name / "metadata.json"
        data = json.loads(meta.read_text())
        data["prerun_score"] = {"total": total}
        meta.write_text(json.dumps(data))
    assert run(toy_root, "--domain", "toy", "--pilot", "--confirm") == 0
    assert not (toy_root / "results" / "t1.jsonl").exists()
    r = rows(toy_root, "results/pilot/t1.jsonl")
    assert sorted({x["task"] for x in r}) == ["e3", "e4", "echo2"] and all(x["trial"] == 1 for x in r)


# --------------------------------------------------------------------- regrade


def test_regrade_reproduces_verdicts_offline_and_never_edits_the_original(toy_root, capsys):
    run(toy_root, "--domain", "toy", "--task", "echo", "--limit-trials", "2", "--confirm")
    original = (toy_root / "results" / "t1.jsonl").read_text()
    calls = Scripted.calls
    assert run(toy_root, "--regrade", str(toy_root / "results" / "t1.jsonl")) == 0
    assert Scripted.calls == calls, "regrade must not call any provider"
    assert "2 match" in capsys.readouterr().out
    assert (toy_root / "results" / "t1.jsonl").read_text() == original
    assert (toy_root / "results" / "regrade" / "t1.jsonl").exists()


def test_regrade_detects_a_changed_verdict(toy_root, capsys):
    one_trial(toy_root)
    t = toy_root / "transcripts" / "fake-a" / "toy" / "echo" / "trial_1.txt"
    t.write_text(t.read_text().replace("return 2 * x", "return x + x + 1"))
    assert run(toy_root, "--regrade", str(toy_root / "results" / "t1.jsonl")) == 1
    assert "mismatch" in capsys.readouterr().out.lower()


# ------------------------------------------------------------ manifest and freeze


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def frozen(toy_root):
    git(toy_root, "init", "-q")
    git(toy_root, "config", "user.email", "t@example.com")
    git(toy_root, "config", "user.name", "t")
    write(toy_root / ".gitignore", "results/\ntranscripts/\n.dry_run/\n")
    assert run(toy_root, "--write-manifest") == 0
    git(toy_root, "add", "-A")
    git(toy_root, "commit", "-q", "-m", "freeze")
    return toy_root


def test_manifest_lists_shipped_tasks_only(toy_root):
    assert run(toy_root, "--write-manifest") == 0
    m = json.loads((toy_root / "results" / "manifest.json").read_text())
    assert set(m["tasks"]) == {"toy/echo", "toy/echo2", "toy2/other"}
    entry = m["tasks"]["toy/echo"]
    assert entry["grader_version"] and entry["files"]["tasks/toy/echo/prompt.md"]
    assert any(k.startswith("reference/toy/echo/") for k in entry["files"])
    assert len(m["manifest_hash"]) == 64


def test_final_runs_on_a_clean_tree_with_matching_hashes(frozen):
    assert run(frozen, "--final", "--domain", "toy", "--task", "echo", "--limit-trials", "1", "--confirm") == 0
    row = rows(frozen)[0]
    manifest = json.loads((frozen / "results" / "manifest.json").read_text())
    assert row["manifest_hash"] == manifest["manifest_hash"] and row["final"] is True


def test_final_refuses_without_a_manifest(toy_root, capsys):
    git(toy_root, "init", "-q")
    assert run(toy_root, "--final", "--domain", "toy", "--confirm") == 5
    assert "manifest" in capsys.readouterr().out.lower()


def test_final_refuses_a_dirty_tree(frozen, capsys):
    (frozen / "stray.txt").write_text("uncommitted")
    assert run(frozen, "--final", "--domain", "toy", "--confirm") == 5
    assert "dirty" in capsys.readouterr().out.lower() and Scripted.calls == 0


def test_final_refuses_changed_hashes(frozen, capsys):
    prompt = frozen / "tasks" / "toy" / "echo" / "prompt.md"
    prompt.write_text(prompt.read_text() + "extra sentence\n")
    git(frozen, "add", "-A")
    git(frozen, "commit", "-q", "-m", "edit after freeze")
    assert run(frozen, "--final", "--domain", "toy", "--confirm") == 5
    assert "hash" in capsys.readouterr().out.lower() and Scripted.calls == 0
