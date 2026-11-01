# PENDING

Open work for the eval repository. Update this file every time a task finishes (see `AGENTS.md`).

Legend: 🔴 blocking/urgent, 🟡 next, 🟢 later, ⚪ backlog. Owner = who must act.

## Open tasks

| # | Priority | Task | Owner | Depends on | Status |
|---|:--------:|------|-------|------------|--------|
| 1 | 🔴 | Choose the domain: A (wind-farm QUBO/QAOA), B (policy gates), C (LLM backend reliability) or E (Terraform). See `docs/PLAN.md` section 4. | Owner | none | Waiting |
| 2 | 🔴 | Approve `docs/PLAN.md` and answer open questions 1 to 6 (`docs/PLAN.md` section 8). | Owner | none | Waiting |
| 3 | 🔴 | Push branch `docs/plan` and open the PR (commit `d08603d` plus later commits). | Owner approves, agent pushes | Owner says yes | Waiting |
| 4 | 🟡 | If domain E: decide Terraform (BUSL, external tool) vs OpenTofu (MPL-2.0). | Owner | 1 | Waiting |
| 5 | 🟡 | Phase 1: scaffold on branch `infra/scaffold` (layout, `graders/common.py`, `run_eval.py`, dry run, packaging, secret and licence scripts, CI). Tests first. | Agent | 2 | Not started |
| 6 | 🟡 | Provide model IDs, price source and Vertex/Meta Muse details for the config (fields stay empty until then). | Owner | 5 | Not started |
| 7 | 🟡 | Delete the stray empty file `AGENTS.md.txt` (not created by the agent). | Owner | none | Waiting |
| 8 | 🟢 | Phase 2: one `task/<name>` branch per approved task (prompt, NOTES.md first, reference, grader, tests, verification output). | Agent | 1, 5 | Not started |
| 9 | 🟢 | Pilot run with `--limit-trials 1`, then full trials (3 to 5 per task). Humans run models. | Owner | 6, 8 | Not started |
| 10 | 🟢 | Read failing transcripts and write the README analysis sections (failure analysis, hot take, AI use). | Owner | 9 | Not started |
| 11 | ⚪ | Record the video (up to 5 min) and fill in the description. | Owner | 10 | Not started |
| 12 | ⚪ | Build the ZIP with `scripts/package_zip.py`, complete the pre-submission checklist, upload before 2026-11-09 05:15 GMT. | Owner | 11 | Not started |

## Decisions already made

| Decision | Detail |
|----------|--------|
| Remote | `https://github.com/agustindiazcano/software-ai-eval` (public). Push only after explicit owner approval. |
| Confidential files | Organizer documents live only locally and are git-ignored. |
| Idea sources | The five harvest `.md` reports in the root are inputs only, git-ignored, declared in `PROVENANCE.md` later. |
| Task format (working assumption) | Single-turn code-block deliverables executed on hidden inputs; confirm in plan question 4. |
