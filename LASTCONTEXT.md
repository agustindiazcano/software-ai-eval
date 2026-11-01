# LASTCONTEXT

Latest state of the work, for the next agent session. Update this file every time a task finishes (see `AGENTS.md`). Read it together with `PENDING.md` before doing anything.

Last updated: 2026-10-31

## Where we are

- Project: single code-graded eval for the micro1 Eval Hackathon. Deadline 2026-11-09 05:15 GMT.
- Phase 0 is done: `docs/PLAN.md` lists 51 candidate tasks and four domain options (A wind-farm QUBO/QAOA, B policy gates, C LLM backend reliability, E Terraform). Recommendation in the plan: E, then A, then B. **The owner has not chosen a domain yet.**
- Nothing else is built: no scaffold, no tasks, no graders, no model has been run.
- Git: repository initialised, remote `origin` set to `https://github.com/agustindiazcano/software-ai-eval`. Current branch `docs/plan` holds commit `d08603d` (AGENTS.md, .gitignore, docs/PLAN.md) plus the commit that adds this file. **Nothing has been pushed.**

## Files and what they are

| Path | Role | In git? |
|------|------|---------|
| `AGENTS.md` | Rules for any agent. Authoritative. | Yes |
| `PENDING.md` | Open task list with priorities. | Yes |
| `LASTCONTEXT.md` | This file. | Yes |
| `docs/PLAN.md` | Phase 0 plan, candidates, options, open questions. | Yes |
| `.gitignore` | Ignores `.env`, organizer docs, harvest reports, Terraform artefacts. | Yes |
| `docs/reglas.md`, `docs/acuerdo-participacion.md` | Copies of confidential organizer documents, local only. | No (ignored) |
| `afaw-engine-gitlab.md`, `agentic-mcp-engine.md`, `astrophysics-data-simulations.md`, `ibm-bob-mcp-agent-guard.md`, `qwind-qaoa-windfarm.md` | Harvest reports from earlier projects: idea sources only. | No (ignored) |
| `AGENTS.md.txt` | Stray empty file, not created by the agent. Owner may delete it. | Untracked |

## Decisions and constraints to remember

- Follow `AGENTS.md`: one branch per change, TDD, never merge, never push without explicit owner approval, no LLM calls while building, no invented model IDs or prices, no README analysis sections.
- Do not copy organizer text or other repositories into the repo. Ideas are rewritten as synthetic material and declared in `PROVENANCE.md`.
- Conversation with the owner is in Spanish, with Markdown tables and the traffic-light priorities (🔴 🟡 🟢 ⚪) from their global preferences. Files are in English.
- Terraform (domain E) is BUSL-licensed: external tool only, never shipped; providers must not be committed.
- Environment on this machine: Python 3.12.4, pytest 9.1.1, numpy 2.2.6, scipy 1.14.1, qiskit 2.5.2, git 2.43.0, Terraform 1.16.2.

## Next step

1. Ask the owner for the domain choice and approval of the plan (PENDING items 1 and 2).
2. On approval, ask whether to push `docs/plan` and open the PR (PENDING item 3).
3. Then start Phase 1 on branch `infra/scaffold`, tests first (PENDING item 5).

## Prompt for the next session

Copy this into the next agent session:

```
Read AGENTS.md first, then LASTCONTEXT.md and PENDING.md, and follow them exactly.
Reply to the owner in Spanish, with tables and traffic-light priorities.
Do not push, merge, call any LLM or invent model IDs or prices.
Start with the highest-priority open item in PENDING.md that does not depend on an
owner decision still marked "Waiting". If every open item is waiting on the owner,
summarise the state in a short table and ask for the decision.
When you finish a task: commit, update PENDING.md and LASTCONTEXT.md, then ask the
owner for permission to push.
```

## Update 2026-10-31: Terraform suite built and pushed

- Five terraform tasks are done and pushed: `infra/terraform-harness` plus `task/terraform/{count_to_for_each,unknown_for_each_keys,create_before_destroy_chain,optional_defaults_sensitive,removed_import_migration}`. All have `reviewed_by_owner: false`.
- Layout: `tasks/terraform/<name>/`, `reference/terraform/`, `graders/terraform/`. Synthetic state is `state.synthetic.json` (copied as `terraform.tfstate` by the grader, because `.gitignore` blocks `*.tfstate`).
- Agent context prompt: `tasks/terraform/AGENT_PROMPT.md`. PR bodies and compare URLs: `~/eval-harvest/terraform-pr-bodies.md` (outside the repo). PRs not opened (no `gh`); the owner opens them.
- Open: CI must install Terraform 1.16.2 and build the mirror; `NOTES.md` citations unverified; mirror script needs `python3` (absent on this Windows machine). See PENDING items T1 to T7.
- Note: this section is appended at the end to ease merging with the newer versions of these files on `infra/scaffold`; reconcile the main sections when merging.
