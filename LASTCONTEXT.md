# LASTCONTEXT

Latest state of the work, for the next agent session. Update this file every time a task finishes (see `AGENTS.md`). Read it together with `PENDING.md` before doing anything.

Last updated: 2026-11-01

## Where we are

- **Everything is on `main`** (merge commit of PR #13, `cf76981`). Earlier stacked PRs #1 to #12 were merged into their parent branches, so only `docs/plan` had reached `main`; `infra/integrate-all` fixed that (scaffold + protocol + model config + Terraform harness and tasks + first_success_race + dry-run outputs, 364 tests passed and 85 skipped locally). The sections below describe branches that are now merged.
- Terraform suite (five tasks) is on `main`: `tasks/terraform/{count_to_for_each,unknown_for_each_keys,create_before_destroy_chain,optional_defaults_sensitive,removed_import_migration}`, graders in `graders/terraform/`, references and dry-run outputs in `reference/terraform/`. Task F (Google IAM) is not built. Agent context: `tasks/terraform/AGENT_PROMPT.md`.
- All tasks have `reviewed_by_owner: false`. No model has been run and there are no results.

- Project: single code-graded eval for the micro1 Eval Hackathon. Deadline 2026-11-09 05:15 GMT.
- Owner decisions are recorded in `docs/PLAN.md` section 0: full battery of suites (`windfarm_qaoa`, `delivery_gates`, `async_backends`, `terraform`), Terraform kept, organizer files outside the repo, a task ships only with `reviewed_by_owner: true`, model IDs and prices left empty.
- Phase 1 (scaffold) is built on branch `infra/scaffold`: shared grader module `graders/common.py`, tool policy `graders/tools.py`, harness `run_eval.py` (providers, dry run, probe, cost projection, `--confirm`, filters), scripts (`package_zip`, `scan_secrets`, `check_licenses`, `check_organizer_text`, `summarize_results`, `setup_terraform_mirror.sh`), CI matrix, README skeleton, PROVENANCE. 139 tests pass, 1 is skipped (POSIX-only memory limit test, runs in CI on Linux).
- Phase 2 has started only as a candidate: `tasks/async_backends/first_success_race` (prompt saved verbatim, draft NOTES, metadata with `reviewed_by_owner: false`, owner's original grader kept in `docs/legacy/`, ambiguities in `docs/ambiguities.md`) on branch `task/async_backends/first_success_race`. Its grader, reference and wrong/alternative solutions are not built. The rationale items in its NOTES are hypotheses until reproduced by running Python.
- `first_success_race` is now built (branch `task/async_backends/first_success_race`): grader with 15 scenarios in fresh child processes, reference, 3 alternatives, 8 wrong solutions, `NOTES.md`, `verification.txt`, `flake_check.txt` (20/20, mean 4.17 s), `REVIEW.md`. Not reviewed by the owner.
- Queued briefs saved in `docs/briefs/`: `protocol.md` (branch `infra/protocol`), `model_config.md` (branch `infra/model-config`), `task_writing.md` (method for every task). Run decisions are in `docs/RUN_DECISIONS.md`. The pool and ranking are in `docs/POOL.md`, task states in `docs/STATUS.md`.
- Protocol branch `infra/protocol` is built: `docs/EVAL_PROTOCOL.md`, statistics (`scripts/stats.py`), summary tables (`scripts/summarize.py`, replaces `summarize_results.py`), `scripts/select_transcripts.py`, packaging that ships transcripts and results with a 45 MB fallback, and `run_eval.py` with `--pilot`, `--final`, `--regrade`, `--write-manifest`, retries, truncation and infra_error handling. `main` now exists on the remote and is the default branch (base: the first commit).
- Model configuration branch `infra/model-config` is built on top of `infra/protocol`: `modelcfg.py` (schema and validation), `adapters.py` (five providers, no sampling parameters, effort mapping, usage and stop-reason parsing), `budget.py` (entry and provider-group caps), `scripts/check_models.py`, `config/models.example.yaml`. `config/models.toml` and `prices.toml` are removed; prices live in each entry. The effort parameter names (`output_config.effort`, `reasoning.effort`, `thinking_level`, `reasoning_effort`) and the Meta Muse wire formats are from the owner brief and unverified; the owner runs the access check.
- No model has been run. There are no results.

## Handoff and prompt conflicts

The full handoff is saved in `docs/briefs/handoff.md`; section 6 there defines four pieces of work with no other prompt (blind test, clean-room reproduction, provenance table, submission skeleton). They are tracked as PENDING items 18 to 21.

Conflicts between prompts noticed so far, to be confirmed by the owner:
- The protocol brief says the temperature policy lives in config; `docs/RUN_DECISIONS.md` and the handoff say sampling parameters are omitted for every provider. The latter wins; the harness fields for temperature are removed in the `infra/model-config` branch.
- The handoff style rule bans em dashes and emojis in every repo document; `PENDING.md`, `LASTCONTEXT.md` and the briefs use emojis for priorities by the owner's own preference. They are not shipped, so the rule is applied to shipped files only.
- The handoff lists the first scaffold as "Phase 1" and the protocol and model config as separate PRs; the protocol branch changes the harness that the model-config branch will also change, so expect a merge to resolve.

## Ownership (decided by the owner)

The Terraform suite was built by a separate agent session (it has the Terraform data). Other sessions build `delivery_gates`, `async_backends`, `windfarm_qaoa` (and `ephemerides` only if it qualifies), the protocol and the model configuration, using the idea reports in the repo root as data.

## Parallel session warning

Another agent session worked in the same folder and switched the shared working tree to `infra/terraform-harness` (it added `graders/terraform/test_tf_common.py`, commit `49abac7`, on top of the scaffold commits). Two scaffold commits were first made on that branch by mistake; `infra/scaffold` was then moved to the right commit and further scaffold work was committed from a separate git worktree (`../software-ai-eval-scaffold`). Rules going forward: never switch branches in a working tree another session may be using; use `git worktree add` for your own branch; run `git branch --show-current` before every commit.

## Branches

All feature branches are merged into `main`. Remote and local branches and the `software-ai-eval-*` worktrees can be deleted (PENDING T5).

## Files and what they are

| Path | Role | In git? |
|------|------|---------|
| `AGENTS.md` | Rules for any agent. Authoritative. | Yes |
| `PENDING.md`, `LASTCONTEXT.md` | Open tasks and last context. Not shipped in the ZIP. | Yes |
| `docs/PLAN.md` | Phase 0 plan and owner decisions. Not shipped in the ZIP. | Yes |
| `scripts/organizer_shingles.sha256` | Hashes of 8-word shingles of the organizer documents (no text). | Yes |
| `../organizer-materials/` | Confidential organizer documents. Outside the repo. | No |
| Five harvest reports in the repo root (`*.md` named after earlier projects) | Idea sources only. Git-ignored. | No |
| `AGENTS.md.txt` | Stray empty file, not created by an agent. Owner may delete it. | Untracked |

## Decisions and constraints to remember

- Follow `AGENTS.md`: one branch per change, TDD, never merge, push only after the owner says yes, no LLM calls while building, no invented model IDs or prices, no README analysis sections, no words like "honest" in shipped text.
- Do not copy organizer text or other repositories into the repo. Ideas are rewritten as synthetic material and declared in `PROVENANCE.md`.
- Conversation with the owner is in Spanish, with Markdown tables and the traffic-light priorities (🔴 🟡 🟢 ⚪). Files are in English.
- The provider adapters (Anthropic, OpenAI, Vertex Gemini, Vertex Claude) are written from the SDK interfaces and tested with fakes only; they are unverified against the real APIs and pinned SDK versions.
- Environment on this machine: Python 3.12.4, pytest 9.1.1, numpy 2.2.6, qiskit 2.5.2, git 2.43.0, Terraform 1.16.2.

## Next step

1. Owner: review the merged work and each task, then set `reviewed_by_owner: true` (PENDING 1, 2).
2. Agent, no owner decision needed: provenance table (item 20), submission skeleton (item 21), style check (item 23), then `delivery_gates` and `windfarm_qaoa` tasks (item 12), Terraform task F (item 3).

## Prompt for the next session

Copy this into the next agent session:

```
Read AGENTS.md first, then LASTCONTEXT.md and PENDING.md, and follow them exactly.
Reply to the owner in Spanish, with tables and traffic-light priorities.
Do not merge, call any LLM or invent model IDs or prices. Push only after the owner says yes.
Everything built so far is on main. Never commit on main or switch branches in the shared
folder: use `git worktree add ../software-ai-eval-<name> -b <branch> main`, and run
`git branch --show-current` before every commit. Stacked PRs merge into their parent branch,
not main, so open each PR against main (or merge the parent first).
Start with the highest-priority open item in PENDING.md owned by the Agent that does not
depend on an owner decision still marked "Waiting" (items 20, 21, 23, then 12 and 3).
If every open item is waiting on the owner, summarise the state in a short table and ask.
Follow docs/briefs/task_writing.md for every task. When you finish: commit, update
PENDING.md and LASTCONTEXT.md, then ask the owner for permission to push.
```

## Update 2026-11-01: terraform finish (branch `infra/terraform-finish`)

- Sixth terraform task `least_privilege_deployer_iam` (static, python-hcl2) is included; 22 tests. Role contents and provider arguments were checked against Google and provider documentation.
- Documentation citations of the Terraform `NOTES.md` files re-checked against the Terraform docs. The docs do not say that `moved` addresses must be constant; Terraform 1.16.2 rejects expressions there at `init` ("A single static variable reference is required"), now written in `count_to_for_each/NOTES.md`.
- `scripts/setup_terraform_mirror.sh` works without python3 and has tests.
- Not done: a real model pilot (needs the owner's keys and model IDs); `reviewed_by_owner` stays `false` for every task.

## Update 2026-11-01: cloud evidence for `least_privilege_deployer_iam` (branch `docs/iam-cloud-evidence`, based on `infra/terraform-finish`)

- NOTES.md has a new section "Verified by running it" and a "Not established" list. The prompt's sentence about the earlier attempt now describes what was observed (the deploy is accepted, reading its operation returns 403 `run.operations.get`). The grader and the 13 expected grants are unchanged. The task has not run on any model, so this is not tuning.
- A second session ran `gcloud beta run worker-pools deploy` as the deployer: operations 403 without the custom role, success with it. All test resources were deleted and the project IAM policy matched its baseline (only the etag changed).
- Not established: Artifact Registry permissions (Docker daemon unresponsive, no private image could be pushed).
- The raw evidence stays outside the repo (it contains account and project ids).
