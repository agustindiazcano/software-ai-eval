"""Model configuration: schema, validation and the ModelSpec used by the harness.

The filled-in file is `config/models.yaml` (git-ignored). `config/models.example.yaml` holds placeholders.
Sampling parameters are never configurable: any `temperature`, `top_p` or `top_k` field is an error,
and every provider runs at its own default. Tools are never enabled: any tool, web search, grounding or
code execution field is an error and `tools_policy` can only be `none`. Enabled entries must be complete; disabled entries are
only checked for forbidden fields, names and enumerations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ConfigError(Exception):
    pass


SAMPLING_FIELDS = ("temperature", "top_p", "top_k")
# Tools are never enabled: no function calling, web search, grounding, code execution or file search.
TOOL_FIELDS = ("tools", "tool_choice", "tool_config", "functions", "function_call", "web_search", "google_search",
               "grounding", "code_execution", "code_interpreter", "file_search", "retrieval", "mcp", "computer_use")
TOOLS_POLICY = "none"
SEED_PROVIDERS = ("vertex_gemini",)  # the others reject it, deprecate it or do not document it
FORBIDDEN_FIELDS = SAMPLING_FIELDS + TOOL_FIELDS
TIERS = ("small", "mid", "frontier")
ROLES = ("primary", "effort_sanity", "control_extra")
EFFORTS = ("low", "medium", "high")
MUSE_PROTOCOLS = ("responses", "chat_completions", "messages")
SAMPLING_POLICY = "provider_default_not_sent"
ALLOWED_FIELDS = {
    "name", "enabled", "provider", "model_id", "tier", "role", "effort", "max_output_tokens", "sampling_policy",
    "endpoint", "auth", "prices", "budget_usd", "notes", "trials", "not_controllable", "system_prompt", "tools_policy", "seed",
}
ALIAS = re.compile(r"^(latest|default)$|-latest$", re.IGNORECASE)
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def min_output_tokens(effort) -> int:
    return {"high": 32768, "medium": 16384}.get(effort, 4096)


@dataclass
class ModelSpec:
    name: str
    provider: str
    model_id: str | None = None
    tier: str = "mid"
    role: str = "primary"
    effort: str | None = None
    max_tokens: int = 16384
    trials: int = 3
    enabled: bool = True
    base_url: str | None = None
    protocol: str | None = None
    region: str | None = None
    auth_env: tuple = ()
    prices: dict = field(default_factory=dict)
    budget_usd: float | None = None
    notes: str = ""
    sampling_policy: str = SAMPLING_POLICY
    tools_policy: str = TOOLS_POLICY
    seed: int | None = None
    not_controllable: tuple = ()
    system_prompt: str | None = None

    @property
    def label(self) -> str:
        return self.name

    @property
    def condition(self) -> str:
        """The isolated condition this entry runs under (no tools, no search): one per effort level."""
        return f"isolated_{self.effort or 'default'}"

    def settings(self) -> dict:
        raw = {"sampling_policy": self.sampling_policy, "tools": self.tools_policy,
               "seed": self.seed, "max_output_tokens": self.max_tokens, "effort": self.effort, "system_prompt": self.system_prompt}
        return {k: ("not controllable" if k in self.not_controllable else v) for k, v in raw.items()}


@dataclass
class Config:
    models: list
    provider_budgets: dict = field(default_factory=dict)
    trials: int = 3


def _forbidden(obj, path: str) -> list[str]:
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            here = f"{path}.{k}" if path else str(k)
            if k in FORBIDDEN_FIELDS:
                found.append(here)
            found += _forbidden(v, here)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found += _forbidden(v, f"{path}[{i}]")
    return found


def validate_entry(raw: dict, providers) -> list[str]:
    name = raw.get("name") or "<unnamed>"
    problems: list[str] = []

    def bad(msg: str) -> None:
        problems.append(f"{name}: {msg}")

    for path in _forbidden(raw, ""):
        what = ("tools, web search and code execution are never enabled" if path.split(".")[-1] in TOOL_FIELDS
                else "sampling parameters are never sent; every provider runs at its default")
        bad(f"forbidden field {path} ({what})")
    for key in raw:
        if key not in ALLOWED_FIELDS and key not in FORBIDDEN_FIELDS:
            bad(f"unknown field {key}")
    if not raw.get("name"):
        problems.append("<unnamed>: missing required field name")
    if raw.get("provider") not in providers:
        bad(f"provider {raw.get('provider')!r} is not one of {sorted(providers)}")
    if raw.get("tier") not in TIERS:
        bad(f"tier {raw.get('tier')!r} is not one of {list(TIERS)}")
    if raw.get("role") not in ROLES:
        bad(f"role {raw.get('role')!r} is not one of {list(ROLES)}")
    if raw.get("effort") is not None and raw["effort"] not in EFFORTS:
        bad(f"effort {raw['effort']!r} is not one of {list(EFFORTS)} or null")
    if raw.get("sampling_policy", SAMPLING_POLICY) != SAMPLING_POLICY:
        bad(f"sampling_policy must be {SAMPLING_POLICY}")
    if raw.get("seed") is not None:
        if not isinstance(raw["seed"], int) or isinstance(raw["seed"], bool) or raw["seed"] < 0:
            bad("seed must be a non-negative integer")
        if raw.get("provider") not in SEED_PROVIDERS:
            bad(f"provider {raw.get('provider')!r} does not take a seed (only {sorted(SEED_PROVIDERS)} do)")
    if raw.get("tools_policy", TOOLS_POLICY) != TOOLS_POLICY:
        bad(f"tools_policy must be {TOOLS_POLICY} (no tools, web search or code execution for any model)")
    if not raw.get("enabled", True):
        return problems

    model_id = raw.get("model_id")
    if not model_id:
        bad("missing required field model_id")
    elif ALIAS.search(str(model_id)):
        bad(f"model_id {model_id!r} is an alias; use an exact pinned version id")
    elif str(model_id).startswith("<"):
        bad("model_id is still a placeholder")
    prices = raw.get("prices") or {}
    for key in ("input", "output"):
        if prices.get(key) is None:
            bad(f"missing required field prices.{key}")
    if raw.get("budget_usd") is None:
        bad("missing required field budget_usd")
    tokens = raw.get("max_output_tokens")
    need = min_output_tokens(raw.get("effort"))
    if not isinstance(tokens, int) or tokens < need:
        bad(f"max_output_tokens must be an integer of at least {need} at effort {raw.get('effort')}")
    endpoint = raw.get("endpoint") or {}
    provider = raw.get("provider")
    if provider == "meta_muse":
        if not endpoint.get("base_url"):
            bad("missing required field endpoint.base_url")
        if endpoint.get("protocol") not in MUSE_PROTOCOLS:
            bad(f"endpoint.protocol must be one of {list(MUSE_PROTOCOLS)}")
    if provider == "vertex_gemini" and not endpoint.get("region"):
        bad("missing required field endpoint.region (a value, or env:VARIABLE_NAME)")
    envs = (raw.get("auth") or {}).get("env") or []
    if not envs:
        bad("missing required field auth.env (variable names)")
    elif not all(isinstance(e, str) and ENV_NAME.match(e) for e in envs):
        bad("auth.env must hold environment variable names, never values")
    return problems


def _check_cap_parity(entries: list) -> None:
    """Enabled entries at one effort level must share one output cap, so a cap never separates two models."""
    caps: dict = {}
    for raw in entries:
        if raw.get("enabled", True):
            caps.setdefault(raw.get("effort"), {})[raw["name"]] = raw.get("max_output_tokens")
    for effort, by_name in caps.items():
        if len(set(by_name.values())) > 1:
            listed = ", ".join(f"{n}={v}" for n, v in sorted(by_name.items()))
            raise ConfigError(f"max_output_tokens differs among enabled entries at effort {effort}: {listed}; use one ceiling")


def load_config(path) -> Config:
    import adapters  # imported here: adapters imports this module

    path = Path(path)
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    entries = doc.get("models") or []
    problems: list[str] = []
    seen: set = set()
    for raw in entries:
        problems += validate_entry(raw, adapters.PROVIDERS)
        n = raw.get("name")
        if n in seen:
            problems.append(f"{n}: duplicate name")
        seen.add(n)
    if problems:
        raise ConfigError("; ".join(problems))
    default_trials = int(doc.get("trials", 3))
    models = []
    _check_cap_parity(entries)
    for raw in entries:
        ep, au = raw.get("endpoint") or {}, raw.get("auth") or {}
        models.append(ModelSpec(
            name=raw["name"], provider=raw["provider"], model_id=raw.get("model_id"), tier=raw["tier"], role=raw["role"],
            effort=raw.get("effort"), max_tokens=int(raw.get("max_output_tokens") or 0), trials=int(raw.get("trials", default_trials)),
            enabled=bool(raw.get("enabled", True)), base_url=ep.get("base_url"), protocol=ep.get("protocol"), region=ep.get("region"),
            auth_env=tuple(au.get("env") or ()), prices=dict(raw.get("prices") or {}), budget_usd=raw.get("budget_usd"),
            notes=raw.get("notes") or "", sampling_policy=raw.get("sampling_policy", SAMPLING_POLICY),
            tools_policy=raw.get("tools_policy", TOOLS_POLICY), seed=raw.get("seed"),
            not_controllable=tuple(raw.get("not_controllable") or ()), system_prompt=raw.get("system_prompt"),
        ))
    return Config(models=models, provider_budgets=dict(doc.get("provider_budgets") or {}), trials=default_trials)
