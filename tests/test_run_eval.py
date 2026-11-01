"""Harness tests. No real model is ever called: providers are fakes."""

import json
from types import SimpleNamespace

import pytest

import run_eval
from tests.conftest import REFERENCE, WRONG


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
    assert first["settings"]["temperature"] == 0.0 and first["settings"]["max_tokens"] == 256
    assert first["date"] and first["wall_s"] >= 0
    assert first["domain"] == "toy" and first["task"] in {"echo", "echo2"}


def test_wrong_model_answer_is_graded_as_failure(toy_root):
    FakeApi.reply = WRONG
    run(toy_root, "--domain", "toy", "--task", "echo", "--confirm")
    assert all(not r["passed"] for r in read_results(toy_root))


def test_cost_is_null_when_prices_are_missing(toy_root):
    (toy_root / "config" / "prices.toml").write_text("")
    run(toy_root, "--domain", "toy", "--task", "echo", "--confirm", "--limit-trials", "1")
    assert read_results(toy_root)[0]["cost_usd"] is None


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
    text = (toy_root / "config" / "models.toml").read_text().replace(
        'label = "muse"\nenabled = false', 'label = "muse"\nenabled = true'
    )
    (toy_root / "config" / "models.toml").write_text(text)
    assert run(toy_root, "--domain", "toy", "--confirm", "--models", "muse") == 2
    assert "muse" in capsys.readouterr().out.lower()


def test_model_id_can_come_from_environment(toy_root, monkeypatch):
    text = (toy_root / "config" / "models.toml").read_text().replace(
        'model_id = "fake-model-1"', 'model_id_env = "FAKE_MODEL_ID"'
    )
    (toy_root / "config" / "models.toml").write_text(text)
    monkeypatch.setenv("FAKE_MODEL_ID", "from-env-9")
    run(toy_root, "--domain", "toy", "--task", "echo", "--confirm", "--limit-trials", "1")
    assert read_results(toy_root)[0]["model_id"] == "from-env-9"


def test_enabled_model_without_any_id_is_a_config_error(toy_root, capsys):
    text = (toy_root / "config" / "models.toml").read_text().replace('model_id = "fake-model-1"', 'model_id = ""')
    (toy_root / "config" / "models.toml").write_text(text)
    assert run(toy_root, "--domain", "toy", "--confirm") == 2
    assert "model id" in capsys.readouterr().out.lower()


# ------------------------------------------------------------- provider adapters


def spec(provider, **kw):
    base = dict(label="m", provider=provider, model_id="mid", temperature=0.2, max_tokens=99, seed=None, trials=1, enabled=True)
    base.update(kw)
    return run_eval.ModelSpec(**base)


def test_anthropic_adapter_maps_request_and_usage():
    seen = {}

    def create(**kw):
        seen.update(kw)
        return SimpleNamespace(content=[SimpleNamespace(text="hi")], usage=SimpleNamespace(input_tokens=5, output_tokens=7))

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    out = run_eval.AnthropicProvider(spec("anthropic"), client=client).complete("p")
    assert (out.text, out.input_tokens, out.output_tokens) == ("hi", 5, 7)
    assert seen["model"] == "mid" and seen["max_tokens"] == 99 and seen["temperature"] == 0.2
    assert seen["messages"] == [{"role": "user", "content": "p"}]


def test_openai_adapter_maps_request_and_usage():
    seen = {}

    def create(**kw):
        seen.update(kw)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="hi"))],
            usage=SimpleNamespace(prompt_tokens=5, completion_tokens=7),
        )

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    out = run_eval.OpenAIProvider(spec("openai", seed=7), client=client).complete("p")
    assert (out.text, out.input_tokens, out.output_tokens) == ("hi", 5, 7)
    assert seen["model"] == "mid" and seen["seed"] == 7 and seen["temperature"] == 0.2
    assert seen["max_completion_tokens"] == 99


def test_vertex_gemini_adapter_maps_request_and_usage():
    seen = {}

    def generate_content(**kw):
        seen.update(kw)
        return SimpleNamespace(
            text="hi",
            usage_metadata=SimpleNamespace(prompt_token_count=5, candidates_token_count=7),
        )

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    out = run_eval.VertexGeminiProvider(spec("vertex_gemini", seed=3), client=client).complete("p")
    assert (out.text, out.input_tokens, out.output_tokens) == ("hi", 5, 7)
    assert seen["model"] == "mid" and seen["contents"] == "p"
    assert seen["config"] == {"temperature": 0.2, "max_output_tokens": 99, "seed": 3}


def test_vertex_claude_uses_the_anthropic_message_shape():
    def create(**kw):
        return SimpleNamespace(content=[SimpleNamespace(text="ok")], usage=SimpleNamespace(input_tokens=1, output_tokens=2))

    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    out = run_eval.VertexClaudeProvider(spec("vertex_claude"), client=client).complete("p")
    assert out.text == "ok"


def test_required_env_names():
    assert run_eval.AnthropicProvider.required_env == ("ANTHROPIC_API_KEY",)
    assert run_eval.OpenAIProvider.required_env == ("OPENAI_API_KEY",)
    assert run_eval.VertexGeminiProvider.required_env == ("GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION")
    assert run_eval.VertexClaudeProvider.required_env == ("GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION")


def test_meta_muse_placeholder_refuses_to_run():
    with pytest.raises(run_eval.NotConfigured):
        run_eval.MetaMuseProvider(spec("meta_muse")).complete("p")


def test_committed_model_config_is_fully_disabled_and_has_no_ids():
    import tomllib
    from pathlib import Path

    cfg = tomllib.loads((Path(run_eval.__file__).parent / "config" / "models.toml").read_text())
    assert cfg["model"], "config must list the supported providers"
    for m in cfg["model"]:
        assert m["enabled"] is False and not m.get("model_id")
    assert any(m["provider"] == "meta_muse" for m in cfg["model"])
