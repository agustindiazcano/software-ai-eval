"""Provider adapters, tested with fake clients and fake HTTP. No provider is contacted."""

from types import SimpleNamespace as NS

import pytest

import adapters
import run_eval
from modelcfg import ModelSpec

SAMPLING = {"temperature", "top_p", "top_k"}


def spec(provider, **kw):
    base = dict(name="m", provider=provider, model_id="pinned-id-1", effort="medium", max_tokens=16384, auth_env=("FAKE_KEY",))
    base.update(kw)
    return ModelSpec(**base)


def keys(obj):
    found = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.add(k)
            found |= keys(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            found |= keys(v)
    return found


MUSE = dict(base_url="https://muse.example.invalid/v1", protocol="responses")
PROVIDERS = [("anthropic", {}), ("openai", {}), ("vertex_gemini", {}), ("meta_muse", MUSE)]


@pytest.mark.parametrize("name,extra", PROVIDERS)
@pytest.mark.parametrize("effort", ["low", "medium", "high", None])
def test_payloads_never_contain_sampling_parameters(name, extra, effort):
    body = adapters.PROVIDERS[name](spec(name, effort=effort, **extra)).build_payload("hello")
    assert not (keys(body) & SAMPLING)


TOOL_KEYS = {
    "tools", "tool_choice", "tool_config", "functions", "function_call", "google_search", "google_search_retrieval",
    "web_search", "web_search_preview", "grounding", "code_execution", "code_interpreter", "file_search", "retrieval",
    "mcp", "computer_use",
}


@pytest.mark.parametrize("name,extra", PROVIDERS)
@pytest.mark.parametrize("effort", ["low", "medium", "high", None])
@pytest.mark.parametrize("probe", [False, True])
def test_payloads_never_enable_tools_search_or_code_execution(name, extra, effort, probe):
    body = adapters.PROVIDERS[name](spec(name, effort=effort, **extra)).build_payload("hello", probe_sampling=probe)
    assert not (keys(body) & TOOL_KEYS)


@pytest.mark.parametrize("protocol", ["responses", "chat_completions", "messages"])
def test_meta_muse_payload_has_no_tools_on_any_protocol(protocol):
    p = adapters.MetaMuseProvider(spec("meta_muse", base_url="https://x.invalid/v1", protocol=protocol))
    assert not (keys(p.build_payload("hello")) & TOOL_KEYS)


@pytest.mark.parametrize("name,extra", PROVIDERS)
def test_the_sampling_probe_is_the_only_way_to_send_temperature(name, extra):
    body = adapters.PROVIDERS[name](spec(name, **extra)).build_payload("hello", probe_sampling=True)
    assert "temperature" in keys(body)


def test_anthropic_payload_and_effort_mapping():
    body = adapters.AnthropicProvider(spec("anthropic")).build_payload("hello")
    assert body == {"model": "pinned-id-1", "max_tokens": 16384, "messages": [{"role": "user", "content": "hello"}],
                    "output_config": {"effort": "medium"}}
    assert "output_config" not in adapters.AnthropicProvider(spec("anthropic", effort=None)).build_payload("x")


def test_openai_uses_the_responses_api_shape():
    body = adapters.OpenAIProvider(spec("openai", effort="high", max_tokens=32768)).build_payload("hello")
    assert body == {"model": "pinned-id-1", "input": "hello", "max_output_tokens": 32768, "reasoning": {"effort": "high"}}
    assert "reasoning" not in adapters.OpenAIProvider(spec("openai", effort=None)).build_payload("x")


def test_gemini_maps_effort_to_thinking_level():
    body = adapters.VertexGeminiProvider(spec("vertex_gemini", effort="low")).build_payload("hello")
    assert body == {"model": "pinned-id-1", "contents": "hello",
                    "config": {"max_output_tokens": 16384, "thinking_config": {"thinking_level": "low"}}}


def test_there_is_no_vertex_claude_provider():
    assert set(adapters.PROVIDERS) == {"anthropic", "openai", "vertex_gemini", "meta_muse", "adaption"}
    assert "vertex_claude" not in adapters.PROVIDERS
    assert not hasattr(adapters, "VertexClaudeProvider")


def test_meta_muse_reads_its_key_from_the_variable_meta_documents():
    assert adapters.MetaMuseProvider.required_env == ("MODEL_API_KEY",)


@pytest.mark.parametrize(
    "protocol,path,expected",
    [("responses", "/responses", {"model", "input", "max_output_tokens", "reasoning"}),
     ("chat_completions", "/chat/completions", {"model", "messages", "max_completion_tokens", "reasoning_effort"}),
     ("messages", "/messages", {"model", "max_tokens", "messages", "reasoning_effort"})],
)
def test_meta_muse_payload_follows_the_configured_protocol(protocol, path, expected):
    p = adapters.MetaMuseProvider(spec("meta_muse", base_url="https://muse.example.invalid/v1/", protocol=protocol))
    body = p.build_payload("hello")
    assert set(body) == expected
    assert p.url() == "https://muse.example.invalid/v1" + path


def test_meta_muse_effort_is_nested_for_responses_and_flat_for_chat_completions():
    resp = adapters.MetaMuseProvider(spec("meta_muse", base_url="https://x.invalid/v1", protocol="responses"))
    chat = adapters.MetaMuseProvider(spec("meta_muse", base_url="https://x.invalid/v1", protocol="chat_completions"))
    assert resp.build_payload("hello")["reasoning"] == {"effort": "medium"}
    assert chat.build_payload("hello")["reasoning_effort"] == "medium"
    assert "reasoning" not in adapters.MetaMuseProvider(
        spec("meta_muse", base_url="https://x.invalid/v1", protocol="responses", effort=None)).build_payload("hello")


# ------------------------------------------------------------------ responses


def test_anthropic_response_parsing_and_request_shape():
    seen = {}

    def create(**kw):
        seen.update(kw)
        return NS(content=[NS(text="hi")], usage=NS(input_tokens=5, output_tokens=7), stop_reason="max_tokens", model="echoed-id")

    c = adapters.AnthropicProvider(spec("anthropic"), client=NS(messages=NS(create=create))).complete("p")
    assert (c.text, c.input_tokens, c.output_tokens, c.stop_reason, c.model_id_echo) == ("hi", 5, 7, "max_tokens", "echoed-id")
    assert seen["extra_body"] == {"output_config": {"effort": "medium"}} and not (set(seen) & SAMPLING)
    assert run_eval.is_truncated("anthropic", c.stop_reason)


def test_openai_response_includes_reasoning_tokens_and_incomplete_status():
    def create(**kw):
        assert not (keys(kw) & SAMPLING)
        return NS(output_text="hi", status="incomplete", incomplete_details=NS(reason="max_output_tokens"), model="oa-echo",
                  usage=NS(input_tokens=5, output_tokens=40, output_tokens_details=NS(reasoning_tokens=30)))

    c = adapters.OpenAIProvider(spec("openai"), client=NS(responses=NS(create=create))).complete("p")
    assert (c.text, c.input_tokens, c.output_tokens, c.reasoning_tokens, c.model_id_echo) == ("hi", 5, 40, 30, "oa-echo")
    assert c.stop_reason == "max_output_tokens" and run_eval.is_truncated("openai", c.stop_reason)


def test_openai_completed_response_is_not_truncated():
    def create(**kw):
        return NS(output_text="ok", status="completed", incomplete_details=None, model="m",
                  usage=NS(input_tokens=1, output_tokens=2, output_tokens_details=None))

    c = adapters.OpenAIProvider(spec("openai"), client=NS(responses=NS(create=create))).complete("p")
    assert c.stop_reason == "completed" and c.reasoning_tokens is None and not run_eval.is_truncated("openai", c.stop_reason)


def test_gemini_counts_thinking_tokens_as_output():
    def generate_content(**kw):
        return NS(text="hi", model_version="g-echo", candidates=[NS(finish_reason=NS(name="MAX_TOKENS"))],
                  usage_metadata=NS(prompt_token_count=5, candidates_token_count=7, thoughts_token_count=4))

    c = adapters.VertexGeminiProvider(spec("vertex_gemini"), client=NS(models=NS(generate_content=generate_content))).complete("p")
    assert (c.input_tokens, c.output_tokens, c.reasoning_tokens, c.stop_reason, c.model_id_echo) == (5, 11, 4, "MAX_TOKENS", "g-echo")
    assert run_eval.is_truncated("vertex_gemini", c.stop_reason)


@pytest.mark.parametrize(
    "protocol,reply",
    [("responses", {"output_text": "hi", "status": "completed", "model": "mu", "usage": {"input_tokens": 3, "output_tokens": 9, "output_tokens_details": {"reasoning_tokens": 5}}}),
     ("chat_completions", {"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}], "model": "mu", "usage": {"prompt_tokens": 3, "completion_tokens": 9, "completion_tokens_details": {"reasoning_tokens": 5}}}),
     ("messages", {"content": [{"type": "text", "text": "hi"}], "stop_reason": "end_turn", "model": "mu", "usage": {"input_tokens": 3, "output_tokens": 9}})],
)
def test_meta_muse_parses_each_protocol(protocol, reply, monkeypatch):
    monkeypatch.setenv("FAKE_KEY", "FIXTURE_NOT_A_REAL_KEY_12345")
    calls = []

    def post(url, headers, body, timeout):
        calls.append((url, headers, body))
        return 200, reply

    c = adapters.MetaMuseProvider(spec("meta_muse", base_url="https://muse.example.invalid/v1", protocol=protocol), post=post).complete("p")
    assert (c.text, c.input_tokens, c.output_tokens, c.model_id_echo) == ("hi", 3, 9, "mu")
    assert calls[0][1]["Authorization"] == "Bearer FIXTURE_NOT_A_REAL_KEY_12345"
    assert not (keys(calls[0][2]) & SAMPLING)


# --------------------------------------------------------------------- errors


def test_http_errors_carry_status_message_and_the_offending_field(monkeypatch):
    monkeypatch.setenv("FAKE_KEY", "FIXTURE_NOT_A_REAL_KEY_12345")
    post = lambda url, headers, body, timeout: (400, {"error": {"message": "unsupported value", "param": "reasoning_effort"}})
    with pytest.raises(adapters.ProviderHTTPError) as exc:
        adapters.MetaMuseProvider(spec("meta_muse", **MUSE), post=post).complete("p")
    e = exc.value
    assert e.status_code == 400 and e.param == "reasoning_effort" and "unsupported value" in str(e)
    assert not run_eval.is_transient(e)


@pytest.mark.parametrize("status,transient", [(429, True), (503, True), (408, True), (401, False)])
def test_http_error_classification_feeds_the_retry_policy(status, transient, monkeypatch):
    monkeypatch.setenv("FAKE_KEY", "FIXTURE_NOT_A_REAL_KEY_12345")
    post = lambda url, headers, body, timeout: (status, {"error": {"message": "x"}})
    with pytest.raises(adapters.ProviderHTTPError) as exc:
        adapters.MetaMuseProvider(spec("meta_muse", **MUSE), post=post).complete("p")
    assert run_eval.is_transient(exc.value) is transient


def test_keys_never_reach_messages_or_representations(monkeypatch):
    key = "FIXTURE_NOT_A_REAL_KEY_12345"
    monkeypatch.setenv("FAKE_KEY", key)
    post = lambda url, headers, body, timeout: (401, {"error": {"message": f"bad key {key}"}})
    p = adapters.MetaMuseProvider(spec("meta_muse", **MUSE), post=post)
    assert key not in repr(p)
    with pytest.raises(adapters.ProviderHTTPError) as exc:
        p.complete("p")
    assert key not in str(exc.value) and "[REDACTED]" in str(exc.value)


def test_vertex_region_and_project_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "region-from-env")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "project-from-env")
    p = adapters.VertexGeminiProvider(spec("vertex_gemini", region="env:GOOGLE_CLOUD_LOCATION"))
    assert p.resolved_region() == "region-from-env" and p.resolved_project() == "project-from-env"
    assert adapters.VertexGeminiProvider(spec("vertex_gemini", region="fixed-region")).resolved_region() == "fixed-region"


def test_required_env_comes_from_the_entry():
    assert adapters.AnthropicProvider(spec("anthropic", auth_env=("MY_KEY",))).env_names() == ("MY_KEY",)


def test_adaption_provider_builds_payload_and_parses_response():
    provider = adapters.AdaptionProvider(spec("adaption", model_id="gemma-4-31b-it", max_tokens=8192))
    payload = provider.build_payload("generate code", probe_sampling=True)
    assert payload == {"model": "gemma-4-31b-it", "input": "generate code", "max_output_tokens": 8192, "temperature": adapters.PROBE_TEMPERATURE}

    fake_resp = NS(
        output_text="print('hello')",
        status="completed",
        model="gemma-4-31b-it",
        usage=NS(input_tokens=10, output_tokens=20, output_tokens_details=NS(reasoning_tokens=0)),
    )
    fake_client = NS(responses=NS(create=lambda **kw: fake_resp))
    provider._client = fake_client

    completion = provider.complete("generate code")
    assert completion.text == "print('hello')"
    assert completion.input_tokens == 10
    assert completion.output_tokens == 20
    assert completion.reasoning_tokens == 0
    assert completion.stop_reason == "completed"
    assert completion.model_id_echo == "gemma-4-31b-it"
