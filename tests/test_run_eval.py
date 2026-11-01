"""Harness tests. No real model is ever called: providers are fakes."""

import json
from types import SimpleNamespace

import pytest

import run_eval
from tests.conftest import REFERENCE, WRONG, edit_models


class FakeApi(run_eval.Provider):
    """Fake API provider; counts calls and returns canned text and token counts."""

    required_env = ("FAKE_KEY",)
    calls = 0
    reply = REFERENCE
    fail_from = None  # fail on every call number >= fail_from

    def complete(self, prompt):
        type(self).calls += 1
        if type(self).fail_from is not None and type(self).calls >= type(self).fail_from:
            raise RuntimeError("boom")
        return run_eval.Completion(type(self).reply, 100, 50)


@pytest.fixture(autouse=True)
def fake_provider(monkeypatch):
    FakeApi.calls = 0
    FakeApi.reply = REFERENCE
    FakeApi.fail_from = None
    monkeypatch.setitem(run_eval.PROVIDERS, "fake_api", FakeApi)
    monkeypatch.setenv("FAKE_KEY", "FIXTURE_NOT_A_REAL_KEY")
    monkeypatch.delenv("EVAL_STRICT", raising=False)
    monkeypatch.delenv("CI", raising=False)


def run(toy_root, *args):
    return run_eval.main(["--root", str(toy_root), "--run-id", "t1", *args])


def read_results(root, rel="results/t1.jsonl"):
    path = root / rel
    return [json.loads(line) for line in path.read_text().splitlines()]


# ------------------------------------------------------------------ discovery


def test_discovery_skips_unreviewed_and_filters(toy_root):
    names = lambda **kw: [t.name for t in run_eval.discover_tasks(toy_root, **kw)]
    assert names() == ["echo", "echo2", "other"]
    assert names(include_unreviewed=True) == ["draft", "echo", "echo2", "other"]
    assert names(domains=["toy"]) == ["echo", "echo2"]
    assert names(task="echo2") == ["echo2"]


def test_duplicate_task_names_across_domains_are_rejected(toy_root):
    from tests.conftest import make_task

    make_task(toy_root, "third", "echo")
    with pytest.raises(run_eval.ConfigError):
        run_eval.discover_tasks(toy_root)


# ------------------------------------------------------------------- dry run


def test_dry_run_reference_passes_everything_and_writes_artifacts(toy_root, capsys):
    code = run(toy_root, "--dry-run", "--domain", "toy")
    assert code == 0
    rows = read_results(toy_root, ".dry_run/results/t1.jsonl")
    assert len(rows) == 2 * 3  # two tasks x three trials
    assert all(r["passed"] and r["reason"] == "ok" for r in rows)
    assert FakeApi.calls == 0
    transcript = toy_root / ".dry_run" / "transcripts" / "dry-run-reference" / "toy" / "echo" / "trial_1.txt"
    text = transcript.read_text()
    assert "=== PROMPT ===" in text and "=== RAW OUTPUT ===" in text and "=== VERDICT ===" in text


def test_dry_run_wrong_answer_fails_with_distinct_reason(toy_root):
    assert run(toy_root, "--dry-run", "--fake-mode", "wrong", "--domain", "toy", "--task", "echo") == 0
    rows = read_results(toy_root, ".dry_run/results/t1.jsonl")
    assert rows and all(not r["passed"] and r["reason"] == "wrong_output" for r in rows)


def test_limit_trials(toy_root):
    run(toy_root, "--dry-run", "--limit-trials", "1", "--domain", "toy", "--task", "echo")
    assert len(read_results(toy_root, ".dry_run/results/t1.jsonl")) == 1


def test_domain_with_missing_tool_is_skipped_locally_and_fails_in_strict(toy_root, capsys):
    assert run(toy_root, "--dry-run", "--domain", "toy2") == 0
    assert "skipped" in capsys.readouterr().out.lower()
    assert run(toy_root, "--dry-run", "--domain", "toy2", "--strict") == 4


# ------------------------------------------------------------- keys and gating


def test_refuses_to_run_when_keys_are_missing(toy_root, monkeypatch, capsys):
    monkeypatch.delenv("FAKE_KEY")
    assert run(toy_root, "--domain", "toy", "--confirm") == 2
    out = capsys.readouterr().out
    assert "FAKE_KEY" in out and FakeApi.calls == 0


def test_without_confirm_runs_only_a_probe_and_prints_projection(toy_root, capsys):
    code = run(toy_root, "--domain", "toy")
    out = capsys.readouterr().out
    assert code == 3
    assert FakeApi.calls == 1  # one trial of one task per model
    assert "input tokens" in out.lower() and "projected" in out.lower() and "--confirm" in out
    assert not (toy_root / "results" / "t1.jsonl").exists()
    # probe cost: 100 in x $1/M + 50 out x $2/M = $0.0002 ; projection 2 tasks x 3 trials = 6 trials
    assert "0.000200" in out and "0.001200" in out


def test_with_confirm_runs_everything_and_records_tokens_and_cost(toy_root):
    assert run(toy_root, "--domain", "toy", "--confirm") == 0
    rows = read_results(toy_root)
    assert len(rows) == 6 and all(r["passed"] for r in rows)
    first = rows[0]
    assert first["input_tokens"] == 100 and first["output_tokens"] == 50
    assert first["cost_usd"] == pytest.approx(0.0002)
    assert first["model_id"] == "fake-model-1" and first["provider"] == "fake_api"
    assert first["settings"]["sampling_policy"] == "provider_default_not_sent"
    assert first["settings"]["max_output_tokens"] == 16384 and first["settings"]["effort"] == "medium"
    assert "temperature" not in first["settings"] and "top_p" not in first["settings"]
    assert first["date"] and first["wall_s"] >= 0
    assert first["domain"] == "toy" and first["task"] in {"echo", "echo2"}


def test_wrong_model_answer_is_graded_as_failure(toy_root):
    FakeApi.reply = WRONG
    run(toy_root, "--domain", "toy", "--task", "echo", "--confirm")
    assert all(not r["passed"] for r in read_results(toy_root))


def test_missing_prices_block_the_run_and_name_the_field(toy_root, capsys):
    edit_models(toy_root, lambda d: d["models"][0]["prices"].update(input=None))
    assert run(toy_root, "--domain", "toy", "--confirm") == 2
    assert "prices.input" in capsys.readouterr().out and FakeApi.calls == 0


def test_failing_probe_aborts_before_any_spending(toy_root, capsys):
    FakeApi.fail_from = 1
    assert run(toy_root, "--domain", "toy", "--confirm") == 2
    assert "probe failed" in capsys.readouterr().out and FakeApi.calls == 1
    assert not (toy_root / "results" / "t1.jsonl").exists()


def test_provider_errors_are_recorded_not_crashes(toy_root):
    FakeApi.fail_from = 2  # the probe (call 1) succeeds, the real trial fails
    assert run(toy_root, "--domain", "toy", "--task", "echo", "--confirm", "--limit-trials", "1") == 0
    row = read_results(toy_root)[0]
    assert row["status"] == "infra_error" and row["passed"] is False and "boom" in row["error"]


def test_meta_muse_stays_disabled_and_enabling_it_without_config_fails(toy_root, capsys):
    def enable(d):
        d["models"][2].update(enabled=True)
    edit_models(toy_root, enable)
    assert run(toy_root, "--domain", "toy", "--confirm", "--models", "muse") == 2
    out = capsys.readouterr().out.lower()
    assert "muse" in out and "base_url" in out


def test_enabled_model_without_any_id_is_a_config_error(toy_root, capsys):
    edit_models(toy_root, lambda d: d["models"][0].update(model_id=None))
    assert run(toy_root, "--domain", "toy", "--confirm") == 2
    assert "model_id" in capsys.readouterr().out
