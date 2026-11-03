"""Isolated conditions: telemetry that never invents zeros, a condition label per entry, a seed only where
a provider accepts it, one output cap per effort level, and the isolated-conditions table of the summary.
No provider is contacted."""

import json
from types import SimpleNamespace as NS

import pytest

import adapters
import run_eval
from modelcfg import ModelSpec
from scripts import summarize as sm
from tests.conftest import REFERENCE


def spec(provider, **kw):
    base = dict(name="m", provider=provider, model_id="pinned-id-1", effort="medium", max_tokens=16384, auth_env=("FAKE_KEY",))
    base.update(kw)
    return ModelSpec(**base)


# ------------------------------------------------------------ reasoning tokens are reported or None


def gemini_response(thoughts):
    usage = NS(prompt_token_count=5, candidates_token_count=7, thoughts_token_count=thoughts)
    return NS(text="x", usage_metadata=usage, candidates=[], model_version="m")


@pytest.mark.parametrize("thoughts,expected", [(None, None), (0, 0), (57, 57)])
def test_gemini_reasoning_tokens_are_none_when_the_api_does_not_report_them(thoughts, expected):
    client = NS(models=NS(generate_content=lambda **kw: gemini_response(thoughts)))
    c = adapters.VertexGeminiProvider(spec("vertex_gemini"), client=client).complete("p")
    assert c.reasoning_tokens == expected
    assert c.output_tokens == 7 + (thoughts or 0)


@pytest.mark.parametrize("details,expected", [(None, None), (NS(reasoning_tokens=0), 0), (NS(reasoning_tokens=30), 30)])
def test_openai_reasoning_tokens_are_none_when_not_reported(details, expected):
    usage = NS(input_tokens=5, output_tokens=40, output_tokens_details=details)
    resp = NS(output_text="hi", status="completed", model="m", usage=usage)
    c = adapters.OpenAIProvider(spec("openai"), client=NS(responses=NS(create=lambda **kw: resp))).complete("p")
    assert c.reasoning_tokens == expected


@pytest.mark.parametrize("details,expected", [(None, None), (NS(thinking_tokens=30), 30)])
def test_anthropic_reads_the_thinking_token_breakdown_when_present(details, expected):
    usage = NS(input_tokens=5, output_tokens=40, output_tokens_details=details)
    resp = NS(content=[NS(text="hi")], usage=usage, stop_reason="end_turn", model="m")
    c = adapters.AnthropicProvider(spec("anthropic"), client=NS(messages=NS(create=lambda **kw: resp))).complete("p")
    assert c.reasoning_tokens == expected


@pytest.mark.parametrize("protocol", ["responses", "chat_completions", "messages"])
def test_meta_muse_reasoning_tokens_are_none_without_a_breakdown(protocol):
    p = adapters.MetaMuseProvider(spec("meta_muse", base_url="https://x.invalid/v1", protocol=protocol))
    body = {"responses": {"output_text": "hi", "usage": {"input_tokens": 1, "output_tokens": 2}},
            "chat_completions": {"choices": [{"message": {"content": "hi"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 2}},
            "messages": {"content": [{"text": "hi"}], "usage": {"input_tokens": 1, "output_tokens": 2}}}[protocol]
    assert p.parse(body).reasoning_tokens is None


def test_anthropic_call_sets_an_explicit_timeout_so_a_large_max_tokens_is_allowed():
    seen = {}

    def create(**kw):
        seen.update(kw)
        return NS(content=[NS(text="hi")], usage=NS(input_tokens=1, output_tokens=2), stop_reason="end_turn", model="m")

    adapters.AnthropicProvider(spec("anthropic", max_tokens=65536), client=NS(messages=NS(create=create))).complete("p")
    assert seen["timeout"] >= 600 and seen["max_tokens"] == 65536


# ------------------------------------------------------------ seed only where accepted


def test_gemini_sends_the_seed_only_when_the_entry_sets_one():
    assert "seed" not in adapters.VertexGeminiProvider(spec("vertex_gemini")).build_payload("p")["config"]
    body = adapters.VertexGeminiProvider(spec("vertex_gemini", seed=42)).build_payload("p")
    assert body["config"]["seed"] == 42


@pytest.mark.parametrize("name,extra", [("anthropic", {}), ("openai", {}),
                                        ("meta_muse", dict(base_url="https://x.invalid/v1", protocol="responses"))])
def test_providers_that_do_not_take_a_seed_never_send_one(name, extra):
    body = adapters.PROVIDERS[name](spec(name, seed=42, **extra)).build_payload("p")
    assert "seed" not in json.dumps(body)


# ------------------------------------------------------------ condition label


@pytest.mark.parametrize("effort,expected", [("low", "isolated_low"), ("medium", "isolated_medium"),
                                             ("high", "isolated_high"), (None, "isolated_default")])
def test_the_condition_follows_the_effort_level(effort, expected):
    assert ModelSpec(name="m", provider="anthropic", effort=effort).condition == expected


# ------------------------------------------------------------ result rows


class Plain(run_eval.Provider):
    required_env = ("FAKE_KEY",)

    def complete(self, prompt, probe_sampling=False):
        return run_eval.Completion(REFERENCE, 100, 50, stop_reason="end_turn")


@pytest.fixture
def plain(monkeypatch):
    monkeypatch.setitem(run_eval.PROVIDERS, "fake_api", Plain)
    monkeypatch.setenv("FAKE_KEY", "FIXTURE_NOT_A_REAL_KEY_12345")
    monkeypatch.setattr(run_eval, "SLEEP", lambda s: None)


def test_a_result_row_records_condition_latency_in_ms_and_unreported_reasoning_as_none(toy_root, plain):
    code = run_eval.main(["--root", str(toy_root), "--run-id", "t1", "--domain", "toy", "--task", "echo",
                          "--limit-trials", "1", "--confirm"])
    assert code == 0
    row = json.loads((toy_root / "results" / "t1.jsonl").read_text().splitlines()[0])
    assert row["condition"] == "isolated_medium"
    assert row["reasoning_tokens"] is None
    assert isinstance(row["latency_ms"], int) and abs(row["latency_ms"] - round(row["wall_s"] * 1000)) <= 1


# ------------------------------------------------------------ one cap per effort


def _doc(*entries):
    return {"trials": 3, "models": list(entries)}


def test_enabled_entries_at_the_same_effort_must_share_one_output_cap(tmp_path, plain):
    from tests.test_model_config import error_text
    from tests.conftest import entry

    doc = _doc(entry("a", max_output_tokens=16384), entry("b", max_output_tokens=32768))
    assert "max_output_tokens" in error_text(doc, tmp_path)


def test_equal_caps_and_different_efforts_are_accepted(tmp_path, plain):
    from tests.test_model_config import load
    from tests.conftest import entry

    doc = _doc(entry("a", max_output_tokens=32768), entry("b", max_output_tokens=32768),
               entry("c", effort="high", max_output_tokens=65536), entry("off", enabled=False, max_output_tokens=16384))
    assert len(load(doc, tmp_path).models) == 4


# ------------------------------------------------------------ summary table


def trow(model, condition, task, trial, passed, *, truncated=False, latency_ms=1000, out=20, reasoning=None, effort="low"):
    ok = passed and not truncated
    return {
        "run_id": "r1", "model": model, "model_id": "X", "domain": "d1", "task": task, "trial": trial, "status": "ok",
        "passed": ok, "reason": "truncated" if truncated else ("ok" if ok else "wrong_output"), "score": 1.0 if ok else 0.0,
        "cost_usd": 0.01, "wall_s": latency_ms / 1000, "latency_ms": latency_ms, "settings": {"effort": effort},
        "condition": condition, "transcript": f"{model}/d1/{task}/trial_{trial}.txt", "date": "2026-11-02T00:00:00+00:00",
        "input_tokens": 10, "output_tokens": out, "reasoning_tokens": reasoning, "truncated": truncated,
    }


ROWS = [
    trow("m-low", "isolated_low", "t1", 1, True, latency_ms=1000, out=100),
    trow("m-low", "isolated_low", "t1", 2, True, latency_ms=3000, out=100),
    trow("m-low", "isolated_low", "t2", 1, True, latency_ms=2000, out=100),
    trow("m-low", "isolated_low", "t2", 2, False, truncated=True, latency_ms=4000, out=100),
    trow("m-high", "isolated_high", "t1", 1, True, effort="high", latency_ms=9000, out=300, reasoning=100),
    trow("m-high", "isolated_high", "t1", 2, True, effort="high", latency_ms=9000, out=300, reasoning=300),
    trow("m-high", "isolated_high", "t2", 1, True, effort="high", latency_ms=9000, out=300),
    trow("m-high", "isolated_high", "t2", 2, True, effort="high", latency_ms=9000, out=300),
]


def t7_lines(md):
    section = md.split("## T7 Isolated conditions", 1)[1].split("\n## ", 1)[0]
    return {line.split("|")[1].strip(): line for line in section.splitlines() if line.startswith("| m-")}


def test_t7_reports_pass_at_1_truncation_latency_and_tokens_per_entry_and_condition():
    md = sm.build_summary(ROWS)
    lines = t7_lines(md)
    low, high = lines["m-low"], lines["m-high"]
    assert "isolated_low" in low and "75%" in low and "25%" in low and "2500 ms" in low and "100" in low
    assert "isolated_high" in high and "100%" in high and "9000 ms" in high


def test_t7_never_averages_unreported_reasoning_tokens_as_zero():
    lines = t7_lines(sm.build_summary(ROWS))
    assert "not reported" in lines["m-low"]
    assert "200 (2 of 4 reported)" in lines["m-high"]


def test_old_rows_without_the_new_fields_still_summarize():
    rows = [{k: v for k, v in r.items() if k not in ("condition", "latency_ms", "reasoning_tokens", "truncated")} for r in ROWS]
    md = sm.build_summary(rows)
    assert "## T7 Isolated conditions" in md and "2500 ms" in t7_lines(md)["m-low"]
