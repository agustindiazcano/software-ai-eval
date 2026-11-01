# PROVENANCE

Where everything in this repository comes from. Written during the hackathon unless stated otherwise.

## Built during the hackathon

All code in this repository (harness, shared grader module, scripts, tests) and every task, reference solution and grader was written from scratch here, with fresh git history.

| Item | Author | Notes |
|------|--------|-------|
| Harness, scripts, shared grader module | Agustin Diaz-Cano with an AI coding agent | See the AI use section of the README (owner to complete). |
| `first_success_race` prompt and original grader | Agustin Diaz-Cano | Written by the owner. The prompt is saved verbatim. One informal agent run happened before the evaluation protocol existed; it is not a trial and is not used in any result. |
| Terraform task designs (A to F in `docs/PLAN.md`) | Agustin Diaz-Cano | Designed by the owner; behaviours are verified by running Terraform before a task ships. |

## Existed before the hackathon

No code is reused. Task ideas were drawn from four earlier personal projects of the owner, rewritten here as synthetic material. No code, text or history was copied.

| Earlier project | Used as | Notes |
|-----------------|---------|-------|
| afaw-engine-gitlab | Idea source for delivery_gates | Source project history includes AI co-authorship (Claude trailers). |
| agentic-mcp-engine | Idea source for async_backends and delivery_gates | Same. |
| ibm-bob-mcp-agent-guard | Idea source for delivery_gates | Same. |
| qwind-qaoa-windfarm | Idea source for windfarm_qaoa | Same. Public data referenced there is not included here. |
| astrophysics-data-simulations | Reviewed, not used unless the optional ephemerides suite is built | The ephemeris file would be fetched at setup, not shipped. |

## Per-task provenance

One row per task. "New" means conceived for this event. "Idea" means an idea from a named earlier personal project, rewritten from scratch as synthetic material (no code, text or history copied). Tasks inspired by professional work must be fully synthetic: no employer system, schema, naming, data or code. The owner alone confirms that in each task's `REVIEW.md`.

| Task | Suite | Origin |
|------|-------|--------|
| `first_success_race` | async_backends | New for this event (prompt and original grader written by the owner) |
| Terraform tasks A to F (`docs/POOL.md`) | terraform | New for this event (designed by the owner) |
| `equivalent_mutant_exemptions` | delivery_gates | Idea (AF-C2) from the afaw-engine-gitlab report, rewritten as synthetic material |
| Other tasks | various | Added here, one row each, when the task is built. Candidates and their source projects are listed in `docs/POOL.md`. |

## Existing benchmarks

No task is adapted from a public benchmark. If one is, it is listed here before the task ships.

## Organizer materials

Not included. `scripts/check_organizer_text.py` checks that no 8-word run of the organizer documents appears in the repository, using only stored hashes.

## Dependencies and licences

Each dependency is pinned in `requirements*.txt` and checked with `scripts/check_licenses.py` (pip-licenses). Licences below are as declared upstream and are re-verified by that script in CI.

| Dependency | Version | Licence | Used for |
|------------|---------|---------|----------|
| pytest | 9.1.1 | MIT | tests |
| PyYAML | 6.0.3 | MIT | model configuration file |
| anthropic | 2.3.0 | MIT | model provider SDK (real runs only) |
| openai | 3.42.0 | Apache-2.0 | model provider SDK (real runs only) |
| google-genai | 2.34.0 | Apache-2.0 | Vertex Gemini SDK (real runs only) |
| pip-licenses | 5.5.5 | MIT | licence check |
| numpy | 2.2.6 | BSD-3-Clause | windfarm_qaoa suite |
| qiskit | 2.5.2 | Apache-2.0 | windfarm_qaoa suite |
| skyfield, jplephem | 1.54, 2.24 | MIT | optional ephemerides suite |

External tools (not distributed, not packaged):

| Tool | Version | Licence | Notes |
|------|---------|---------|-------|
| Terraform | 1.16.2 (`.terraform-version`) | BUSL 1.1 | Used as an external tool only. The binary and providers are never committed or packaged. |
| hashicorp/local, null, random providers | pinned in the first Terraform task | MPL-2.0 (to be confirmed when pinned) | Fetched once into a local mirror at setup. |
