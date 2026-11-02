"""Configuration schema and validation. No provider is contacted."""

import copy
import subprocess
from pathlib import Path

import pytest
import yaml

import modelcfg
from tests.conftest import entry

ROOT = Path(modelcfg.__file__).resolve().parent


@pytest.fixture(autouse=True)
def register_fake_provider(monkeypatch):
    import adapters
    monkeypatch.setitem(adapters.PROVIDERS, "fake_api", adapters.Provider)


def load(doc, tmp_path):
    path = tmp_path / "models.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return modelcfg.load_config(path)


def doc_with(**changes):
    e = entry("m1")
    e.update(changes)
    return {"models": [e]}


def error_text(doc, tmp_path):
    with pytest.raises(modelcfg.ConfigError) as exc:
        load(doc, tmp_path)
    return str(exc.value)


def test_valid_entry_loads(tmp_path):
    cfg = load(doc_with(), tmp_path)
    m = cfg.models[0]
    assert (m.name, m.provider, m.model_id, m.effort, m.max_tokens, m.budget_usd) == ("m1", "fake_api", "fake-model-1", "medium", 16384, 5.0)
    assert m.prices["input"] == 1.0 and m.auth_env == ("FAKE_KEY",)


@pytest.mark.parametrize("field", ["model_id", "budget_usd"])
def test_missing_required_field_blocks_the_run_and_names_the_field(field, tmp_path):
    msg = error_text(doc_with(**{field: None}), tmp_path)
    assert field in msg and "m1" in msg


@pytest.mark.parametrize("price", ["input", "output"])
def test_missing_price_names_the_field(price, tmp_path):
    prices = dict(entry("x")["prices"])
    prices[price] = None
    assert f"prices.{price}" in error_text(doc_with(prices=prices), tmp_path)


def test_missing_prices_block_entirely(tmp_path):
    e = entry("m1")
    del e["prices"]
    assert "prices" in error_text({"models": [e]}, tmp_path)


@pytest.mark.parametrize("field", ["temperature", "top_p", "top_k"])
def test_sampling_fields_are_forbidden_anywhere_in_the_entry(field, tmp_path):
    assert "forbidden" in error_text(doc_with(**{field: 0.5}), tmp_path).lower()
    nested = doc_with(endpoint={"base_url": None, "protocol": None, "region": None, field: 1})
    assert "forbidden" in error_text(nested, tmp_path).lower()


def test_sampling_fields_are_forbidden_even_in_disabled_entries(tmp_path):
    assert "forbidden" in error_text(doc_with(enabled=False, temperature=0), tmp_path).lower()


def test_only_the_provider_default_policy_is_allowed(tmp_path):
    assert "sampling_policy" in error_text(doc_with(sampling_policy="temperature_zero"), tmp_path)
    e = entry("m1")
    del e["sampling_policy"]
    assert load({"models": [e]}, tmp_path).models[0].sampling_policy == "provider_default_not_sent"


@pytest.mark.parametrize("model_id", ["latest", "claude-latest", "default", "LATEST"])
def test_aliases_are_rejected(model_id, tmp_path):
    assert "alias" in error_text(doc_with(model_id=model_id), tmp_path).lower()


@pytest.mark.parametrize("effort,tokens,ok", [("medium", 16384, True), ("medium", 8000, False), ("high", 32768, True),
                                              ("high", 16384, False), ("low", 8192, True), (None, 8192, True)])
def test_output_cap_minimums_by_effort(effort, tokens, ok, tmp_path):
    doc = doc_with(effort=effort, max_output_tokens=tokens)
    if ok:
        load(doc, tmp_path)
    else:
        assert "max_output_tokens" in error_text(doc, tmp_path)


def test_meta_muse_needs_base_url_and_a_known_protocol(tmp_path):
    base = dict(provider="meta_muse", model_id="muse-x", auth={"env": ["MODEL_API_KEY"]})
    msg = error_text(doc_with(**base), tmp_path)
    assert "base_url" in msg and "protocol" in msg
    bad = doc_with(**base, endpoint={"base_url": "https://example.invalid/v1", "protocol": "grpc", "region": None})
    assert "protocol" in error_text(bad, tmp_path)
    for protocol in ("responses", "chat_completions", "messages"):
        good = doc_with(**base, endpoint={"base_url": "https://example.invalid/v1", "protocol": protocol, "region": None})
        assert load(good, tmp_path).models[0].protocol == protocol


@pytest.mark.parametrize("provider", ["vertex_gemini"])
def test_vertex_needs_a_region_given_directly_or_as_an_env_reference(provider, tmp_path):
    assert "region" in error_text(doc_with(provider=provider), tmp_path)
    ok = doc_with(provider=provider, endpoint={"base_url": None, "protocol": None, "region": "env:GOOGLE_CLOUD_LOCATION"})
    assert load(ok, tmp_path).models[0].region == "env:GOOGLE_CLOUD_LOCATION"


def test_enumerations_and_unknown_provider(tmp_path):
    assert "tier" in error_text(doc_with(tier="huge"), tmp_path)
    assert "role" in error_text(doc_with(role="boss"), tmp_path)
    assert "provider" in error_text(doc_with(provider="nope"), tmp_path)
    assert "effort" in error_text(doc_with(effort="extreme"), tmp_path)


def test_same_model_may_appear_with_different_efforts_but_names_are_unique(tmp_path):
    a = entry("m-medium")
    b = entry("m-high", effort="high", max_output_tokens=32768, role="effort_sanity")
    assert len(load({"models": [a, b]}, tmp_path).models) == 2
    assert "duplicate" in error_text({"models": [entry("x"), entry("x")]}, tmp_path).lower()


def test_auth_env_holds_names_not_values(tmp_path):
    assert "variable names" in error_text(doc_with(auth={"env": ["sk-" + "ant-" + "a" * 30]}), tmp_path)


def test_disabled_entries_are_not_required_to_be_complete(tmp_path):
    cfg = load(doc_with(enabled=False, model_id=None, budget_usd=None, prices={"input": None, "output": None}), tmp_path)
    assert cfg.models[0].enabled is False


def test_all_problems_are_reported_together(tmp_path):
    msg = error_text(doc_with(model_id=None, budget_usd=None, tier="huge"), tmp_path)
    assert "model_id" in msg and "budget_usd" in msg and "tier" in msg


def test_provider_budgets_are_read(tmp_path):
    doc = doc_with()
    doc["provider_budgets"] = {"vertex": 20.0, "meta_muse": 10.0}
    assert load(doc, tmp_path).provider_budgets == {"vertex": 20.0, "meta_muse": 10.0}


def test_committed_example_is_placeholders_only_and_fully_disabled():
    cfg = yaml.safe_load((ROOT / "config" / "models.example.yaml").read_text(encoding="utf-8"))
    providers = {m["provider"] for m in cfg["models"]}
    assert providers == {"anthropic", "openai", "vertex_gemini", "meta_muse"}
    for m in cfg["models"]:
        assert m["enabled"] is False
        assert str(m["model_id"]).startswith("<"), "model ids must be placeholders"
        assert m["prices"]["input"] is None and m["budget_usd"] is None
        assert m["sampling_policy"] == "provider_default_not_sent"
    modelcfg.load_config(ROOT / "config" / "models.example.yaml")  # validates without errors


def test_the_filled_config_is_git_ignored_and_never_tracked():
    assert "config/models.yaml" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    tracked = subprocess.run(["git", "ls-files", "config/models.yaml"], cwd=ROOT, capture_output=True, text=True)
    assert tracked.stdout.strip() == ""


def test_env_example_has_names_only():
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            name, _, value = line.partition("=")
            assert name.isupper() and value.strip() == "", line


def test_vertex_claude_is_not_a_provider_because_claude_runs_on_the_anthropic_api(tmp_path):
    assert "provider" in error_text(doc_with(provider="vertex_claude"), tmp_path)


@pytest.mark.parametrize("field", ["tools", "tool_choice", "web_search", "grounding", "code_execution", "functions"])
def test_a_tool_field_in_an_entry_is_an_error(field, tmp_path):
    msg = error_text(doc_with(**{field: ["anything"]}), tmp_path)
    assert field in msg and "forbidden" in msg


def test_tools_policy_must_be_none(tmp_path):
    assert "tools_policy" in error_text(doc_with(tools_policy="allowed"), tmp_path)
    assert load(doc_with(tools_policy="none"), tmp_path).models[0].tools_policy == "none"


def test_the_default_policy_is_no_tools_and_it_is_recorded_in_the_settings(tmp_path):
    spec = load(doc_with(), tmp_path).models[0]
    assert spec.tools_policy == "none"
    assert spec.settings()["tools"] == "none"


def test_every_committed_example_entry_states_the_tools_policy():
    cfg = yaml.safe_load((ROOT / "config" / "models.example.yaml").read_text(encoding="utf-8"))
    for m in cfg["models"]:
        assert m["tools_policy"] == "none"


def test_the_readme_states_that_tools_and_search_are_off():
    text = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    for phrase in ("no tools", "web search", "code execution", "tools_policy"):
        assert phrase in text
