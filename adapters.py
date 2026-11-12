"""Provider adapters: one small class per provider behind one interface.

Rules for every adapter:
- The request body never contains sampling parameters. `build_payload(prompt, probe_sampling=True)` adds a
  temperature only for the access check that asks whether a provider accepts it.
- `effort` maps to the provider's reasoning control (Anthropic `output_config.effort`, OpenAI
  `reasoning.effort`, Gemini `thinking_level`, Meta Muse `reasoning.effort` on the Responses protocol and
  `reasoning_effort` on Chat Completions). Gemini `thinking_level` was checked against the Vertex API on
  2026-11-02 (LOW, MEDIUM and HIGH accepted, MINIMAL rejected with a 400) and Meta's parameters against
  dev.meta.ai/docs; the Anthropic and OpenAI names are not verified against a live call yet.
- Claude runs through the Anthropic API directly (`anthropic` provider). There is no Vertex Claude provider.
- `complete` returns text, stop reason, input and output tokens (thinking tokens included in the output count
  where the provider bills them as output), reasoning tokens when reported, and the model ID the API echoes.
- Credentials are read from the environment variable names listed in the entry, and are removed from every
  message the adapter raises.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass

from modelcfg import ModelSpec

PROBE_TEMPERATURE = 0.7
# An explicit timeout lets the Anthropic SDK accept a large max_tokens without streaming; the SDK refuses a
# non-streaming call whose estimated time is over 10 minutes unless a timeout is given.
LONG_CALL_TIMEOUT_S = 1800.0


class NotConfigured(Exception):
    pass


class ProviderHTTPError(Exception):
    """An HTTP error from a provider. `status_code` feeds the retry policy; `param` names the offending field."""

    def __init__(self, status_code: int, message: str, param: str | None = None):
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code
        self.message = message
        self.param = param


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    stop_reason: str | None = None
    reasoning_tokens: int | None = None  # None means the API did not report it, never a zero
    model_id_echo: str | None = None


def redact_text(text, env_names) -> str:
    text = str(text)
    for name in env_names or ():
        value = os.environ.get(name, "")
        if len(value) >= 8:
            text = text.replace(value, "[REDACTED]")
    return text


def _get(obj, *path, default=None):
    for p in path:
        obj = obj.get(p) if isinstance(obj, dict) else getattr(obj, p, None)
        if obj is None:
            return default
    return obj


class Provider:
    required_env: tuple = ()

    def __init__(self, spec: ModelSpec, client=None, post=None):
        self.spec = spec
        self._client = client
        self._post = post
        self._client_lock = threading.Lock()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.spec.name}>"

    def env_names(self) -> tuple:
        return tuple(self.spec.auth_env) or tuple(self.required_env)

    def client(self):
        with self._client_lock:  # parallel workers must share one client
            if self._client is None:
                self._client = self.make_client()
        return self._client

    def make_client(self):  # pragma: no cover - needs the real SDK
        raise NotImplementedError

    def build_payload(self, prompt: str, probe_sampling: bool = False) -> dict:
        raise NotImplementedError

    def complete(self, prompt: str, probe_sampling: bool = False) -> Completion:
        raise NotImplementedError

    def resolved_region(self) -> str:
        region = self.spec.region or ""
        return os.environ.get(region[4:], "") if region.startswith("env:") else region

    def resolved_project(self) -> str:
        return os.environ.get("GOOGLE_CLOUD_PROJECT", "")


class AnthropicProvider(Provider):
    required_env = ("ANTHROPIC_API_KEY",)

    def make_client(self):  # pragma: no cover
        import anthropic

        return anthropic.Anthropic()

    def build_payload(self, prompt: str, probe_sampling: bool = False) -> dict:
        body = {"model": self.spec.model_id, "max_tokens": self.spec.max_tokens,
                "messages": [{"role": "user", "content": prompt}]}
        if self.spec.effort:
            body["output_config"] = {"effort": self.spec.effort}
        if probe_sampling:
            body["temperature"] = PROBE_TEMPERATURE
        return body

    def complete(self, prompt: str, probe_sampling: bool = False) -> Completion:
        kwargs = self.build_payload(prompt, probe_sampling)
        if "output_config" in kwargs:
            kwargs["extra_body"] = {"output_config": kwargs.pop("output_config")}
        resp = self.client().messages.create(timeout=LONG_CALL_TIMEOUT_S, **kwargs)
        text = "".join(b.text for b in resp.content if getattr(b, "text", None) is not None)
        return Completion(text, resp.usage.input_tokens, resp.usage.output_tokens,
                          stop_reason=getattr(resp, "stop_reason", None), model_id_echo=getattr(resp, "model", None),
                          reasoning_tokens=_get(resp, "usage", "output_tokens_details", "thinking_tokens"))


class OpenAIProvider(Provider):
    required_env = ("OPENAI_API_KEY",)

    def make_client(self):  # pragma: no cover
        import openai

        return openai.OpenAI(timeout=LONG_CALL_TIMEOUT_S)

    def build_payload(self, prompt: str, probe_sampling: bool = False) -> dict:
        body = {"model": self.spec.model_id, "input": prompt, "max_output_tokens": self.spec.max_tokens}
        if self.spec.effort:
            body["reasoning"] = {"effort": self.spec.effort}
        if probe_sampling:
            body["temperature"] = PROBE_TEMPERATURE
        return body

    def complete(self, prompt: str, probe_sampling: bool = False) -> Completion:
        resp = self.client().responses.create(**self.build_payload(prompt, probe_sampling))
        stop = getattr(resp, "status", None)
        if stop == "incomplete":
            stop = _get(resp, "incomplete_details", "reason", default="incomplete")
        return Completion(
            getattr(resp, "output_text", "") or "", resp.usage.input_tokens, resp.usage.output_tokens,
            stop_reason=stop, reasoning_tokens=_get(resp, "usage", "output_tokens_details", "reasoning_tokens"),
            model_id_echo=getattr(resp, "model", None),
        )


class VertexGeminiProvider(Provider):
    required_env = ("GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION")

    def make_client(self):  # pragma: no cover
        from google import genai
        from google.genai import types

        return genai.Client(
            vertexai=True,
            project=self.resolved_project(),
            location=self.resolved_region(),
            http_options=types.HttpOptions(timeout=int(LONG_CALL_TIMEOUT_S * 1000)),
        )

    def build_payload(self, prompt: str, probe_sampling: bool = False) -> dict:
        config = {"max_output_tokens": self.spec.max_tokens}
        if self.spec.effort:
            config["thinking_config"] = {"thinking_level": self.spec.effort}
        if self.spec.seed is not None:
            config["seed"] = self.spec.seed
        if probe_sampling:
            config["temperature"] = PROBE_TEMPERATURE
        return {"model": self.spec.model_id, "contents": prompt, "config": config}

    def complete(self, prompt: str, probe_sampling: bool = False) -> Completion:
        resp = self.client().models.generate_content(**self.build_payload(prompt, probe_sampling))
        usage = resp.usage_metadata
        thoughts = getattr(usage, "thoughts_token_count", None)
        candidates = getattr(resp, "candidates", None) or []
        finish = getattr(candidates[0], "finish_reason", None) if candidates else None
        finish = getattr(finish, "name", finish)
        return Completion(resp.text or "", usage.prompt_token_count or 0, (usage.candidates_token_count or 0) + (thoughts or 0),
                          stop_reason=str(finish) if finish is not None else None, reasoning_tokens=thoughts,
                          model_id_echo=getattr(resp, "model_version", None))


def _default_post(url: str, headers: dict, body: dict, timeout: float):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8") or "{}")
        except ValueError:
            return exc.code, {"error": {"message": exc.reason}}
    except TimeoutError:
        raise
    except OSError as exc:
        raise ConnectionError(str(exc)) from exc


class MetaMuseProvider(Provider):
    """Meta Muse over plain HTTP; the wire protocol (responses, chat_completions or messages) is set in config."""

    required_env = ("MODEL_API_KEY",)
    PATHS = {"responses": "/responses", "chat_completions": "/chat/completions", "messages": "/messages"}

    def url(self) -> str:
        if self.spec.protocol not in self.PATHS or not self.spec.base_url:
            raise NotConfigured("Meta Muse needs endpoint.base_url and endpoint.protocol in the config entry")
        return self.spec.base_url.rstrip("/") + self.PATHS[self.spec.protocol]

    def build_payload(self, prompt: str, probe_sampling: bool = False) -> dict:
        s, msgs = self.spec, [{"role": "user", "content": prompt}]
        if s.protocol == "responses":
            body = {"model": s.model_id, "input": prompt, "max_output_tokens": s.max_tokens}
        elif s.protocol == "chat_completions":
            body = {"model": s.model_id, "messages": msgs, "max_completion_tokens": s.max_tokens}
        else:
            body = {"model": s.model_id, "max_tokens": s.max_tokens, "messages": msgs}
        if s.effort and s.protocol == "responses":
            body["reasoning"] = {"effort": s.effort}
        elif s.effort:
            body["reasoning_effort"] = s.effort
        elif not s.effort and s.protocol == "chat_completions":
            body["chat_template_kwargs"] = {"thinking": False}
        if probe_sampling:
            body["temperature"] = PROBE_TEMPERATURE
        return body

    def complete(self, prompt: str, probe_sampling: bool = False) -> Completion:
        names = self.env_names()
        key = os.environ.get(names[0], "") if names else ""
        post = self._post or _default_post
        status, data = post(self.url(), {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                            self.build_payload(prompt, probe_sampling), 600)
        if status >= 400:
            err = data.get("error", {}) if isinstance(data, dict) else {}
            message = err.get("message") if isinstance(err, dict) else str(err)
            raise ProviderHTTPError(status, redact_text(message or json.dumps(data)[:300], names),
                                    param=err.get("param") if isinstance(err, dict) else None)
        return self.parse(data)

    def parse(self, d: dict) -> Completion:
        p = self.spec.protocol
        usage = d.get("usage") or {}
        if p == "responses":
            text = d.get("output_text") or "\n".join(
                "".join(c.get("text", "") for c in (o.get("content") or []) if isinstance(c, dict))
                for o in d.get("output", []) if isinstance(o, dict) and o.get("content"))
            stop = d.get("status")
            if stop == "incomplete":
                stop = _get(d, "incomplete_details", "reason", default="incomplete")
            return Completion(text, usage.get("input_tokens", 0), usage.get("output_tokens", 0), stop_reason=stop,
                              reasoning_tokens=_get(usage, "output_tokens_details", "reasoning_tokens"), model_id_echo=d.get("model"))
        if p == "chat_completions":
            choice = (d.get("choices") or [{}])[0]
            return Completion((choice.get("message") or {}).get("content") or "", usage.get("prompt_tokens", 0),
                              usage.get("completion_tokens", 0), stop_reason=choice.get("finish_reason"),
                              reasoning_tokens=_get(usage, "completion_tokens_details", "reasoning_tokens"), model_id_echo=d.get("model"))
        text = "".join(b.get("text", "") for b in d.get("content", []) if isinstance(b, dict))
        return Completion(text, usage.get("input_tokens", 0), usage.get("output_tokens", 0), stop_reason=d.get("stop_reason"),
                          model_id_echo=d.get("model"))


class AdaptionProvider(Provider):
    """Adapt Research models hosted via the Adaption SDK Responses API."""

    required_env = ("ADAPTION_API_KEY",)

    def make_client(self):  # pragma: no cover
        import adaption

        return adaption.Adaption(timeout=LONG_CALL_TIMEOUT_S)

    def build_payload(self, prompt: str, probe_sampling: bool = False) -> dict:
        body = {"model": self.spec.model_id, "input": prompt, "max_output_tokens": self.spec.max_tokens}
        if probe_sampling:
            body["temperature"] = PROBE_TEMPERATURE
        return body

    def complete(self, prompt: str, probe_sampling: bool = False) -> Completion:
        payload = self.build_payload(prompt, probe_sampling)
        payload["stream"] = True
        events = self.client().responses.create(**payload)
        if not hasattr(events, "__iter__") or hasattr(events, "output_text"):
            resp = events
            stop = getattr(resp, "status", None)
            if stop == "incomplete":
                stop = _get(resp, "incomplete_details", "reason", default="incomplete")
            usage = getattr(resp, "usage", None)
            in_tok = getattr(usage, "input_tokens", 0) if usage else 0
            out_tok = getattr(usage, "output_tokens", 0) if usage else 0
            reason_tok = _get(usage, "output_tokens_details", "reasoning_tokens")
            return Completion(
                getattr(resp, "output_text", "") or "",
                in_tok,
                out_tok,
                stop_reason=stop,
                reasoning_tokens=reason_tok,
                model_id_echo=getattr(resp, "model", None),
            )

        text_parts = []
        final_resp = None
        for event in events:
            evt_type = getattr(event, "type", None)
            if evt_type == "response.output_text.delta":
                text_parts.append(getattr(event, "delta", "") or "")
            elif evt_type in ("response.completed", "response.incomplete"):
                final_resp = getattr(event, "response", None)

        full_text = "".join(text_parts)
        stop = getattr(final_resp, "status", None)
        if stop == "incomplete":
            stop = _get(final_resp, "incomplete_details", "reason", default="incomplete")
        usage = getattr(final_resp, "usage", None)
        in_tok = getattr(usage, "input_tokens", 0) if usage else 0
        out_tok = getattr(usage, "output_tokens", 0) if usage else 0
        reason_tok = _get(usage, "output_tokens_details", "reasoning_tokens")
        return Completion(
            full_text,
            in_tok,
            out_tok,
            stop_reason=stop,
            reasoning_tokens=reason_tok,
            model_id_echo=getattr(final_resp, "model", None),
        )


PROVIDERS: dict[str, type] = {
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "vertex_gemini": VertexGeminiProvider,
    "meta_muse": MetaMuseProvider,
    "adaption": AdaptionProvider,
}
