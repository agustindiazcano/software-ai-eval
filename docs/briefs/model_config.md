# Brief: model configuration, provider adapters and access check (supplied by the owner, saved for session continuity)

Branch `infra/model-config`, tests first, never merge. Do not call any LLM or any provider API. All tests use fake HTTP. The owner runs the access check. Read first: `AGENTS.md`, `docs/RUN_DECISIONS.md`, `docs/briefs/protocol.md`.

## 1. Config files

- `config/models.example.yaml`: committed, placeholders only.
- `config/models.yaml`: git-ignored, filled by the owner.
- `.env.example`: variable names only, never values.

Schema per entry (a missing required field blocks the run):

```yaml
models:
  - name: sonnet-mid-medium        # label used in results and tables
    enabled: true
    provider: anthropic            # anthropic | openai | vertex_gemini | meta_muse
    model_id: "<exact pinned id>"  # required, never an alias such as "latest"
    tier: mid                      # small | mid | frontier
    role: primary                  # primary | effort_sanity | control_extra
    effort: medium                 # low | medium | high | null
    max_output_tokens: 16384       # at least 16384 at medium, 32768 at high
    sampling_policy: provider_default_not_sent   # the only allowed value
    endpoint:
      base_url: null               # required for meta_muse
      protocol: null               # responses | chat_completions | messages (meta_muse)
      region: null                 # required for vertex_*
    auth:
      env: ["ANTHROPIC_API_KEY"]   # names only
    prices:                        # required, USD per 1M tokens
      input: null
      output: null
      cached_input: null
      source_url: null             # official page
      checked_on: null             # date
    budget_usd: null               # hard cap for this entry, required
    notes: ""
```

Rules:
- The harness refuses to run a model whose `model_id`, `prices` or `budget_usd` is empty, with a message naming the missing field.
- `sampling_policy` accepts only `provider_default_not_sent`. Any `temperature`, `top_p` or `top_k` field in the config is a validation error.
- Vertex authenticates with Application Default Credentials or a service account file path from an env var. Project and region come from env vars. Nothing secret is ever written to a file in the repo.
- Meta Muse takes its base URL, protocol and key variable from config and env, so the owner can switch protocol without code changes.
- The same model can appear in several entries with different `effort` values (for the sanity check).

## 2. Provider adapters

One small class per provider behind the adapter interface:
- `anthropic`: Messages API. Map `effort` to `output_config.effort`. Never send sampling parameters.
- `openai`: Responses API. Map `effort` to `reasoning.effort`. Never send sampling parameters.
- Claude is used through the `anthropic` provider (the Anthropic API). There is no Vertex Claude provider: on the owner's Google Cloud project Claude models answer 429 (quota), so that route was dropped on 2026-11-02.
- `vertex_gemini`: Google client for Vertex or the Gemini API. Map `effort` to `thinking_level`. Never send sampling parameters.
- `meta_muse`: protocol chosen in config. Map `effort` to `reasoning.effort` on the Responses protocol and to `reasoning_effort` on Chat Completions. The key is read from `MODEL_API_KEY`. Never send sampling parameters.

If the official docs for a provider name a different parameter, change the mapping and say so in the report. Each adapter returns: text, stop reason, input tokens, output tokens, reasoning tokens when the API reports them, the model ID echoed by the API, latency. It maps errors to the protocol categories (`truncated`, `infra_error` after retries) and redacts keys from every log line and transcript.

## 3. Access check (owner runs it)

`scripts/check_models.py`, with `--model <name>` and `--all`:
- One tiny request per enabled model (small `max_output_tokens`, trivial prompt).
- Prints per model: configured ID against the ID the API echoes, whether the effort parameter was accepted, the stop reason, token usage and the cost of the check.
- A 400 prints the provider message and which field it points to.
- Optional `--probe-sampling`, off by default: one extra request per model that sends `temperature`, to record whether the provider accepts or rejects it. Output goes to `docs/ACCESS_CHECK.md` with no secrets. This resolves the unverified sampling rules in `docs/RUN_DECISIONS.md`.
- Exit code is nonzero if any enabled model fails.

## 4. Budget guard

Per entry and per provider, the harness tracks measured spend and stops before exceeding `budget_usd`. Meta credits and any Vertex credits are separate budgets. The projection from the pilot reads these values.

## 5. Tests (fake HTTP, no network)

Payload builders contain no sampling parameters for every provider. Effort mapping is correct per provider. Truncation is detected from the stop reason. Usage parsing includes reasoning tokens when present. Error mapping and retry behave as in the protocol. Keys never appear in logs or transcripts. Config validation rejects missing fields and forbidden fields.

## 6. README

Add the mechanical section: how to fill `config/models.yaml`, the env var names per provider, how to run the access check.

## Do not

Invent model IDs, regions, prices or endpoints. Read or write real keys. Call any provider.
