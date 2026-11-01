# PENDING

Open work for the eval repository. Update this file every time a task finishes (see `AGENTS.md`).

Legend: 🔴 blocking/urgent, 🟡 next, 🟢 later, ⚪ backlog. Owner = who must act.

## Open tasks

| # | Priority | Task | Owner | Depends on | Status |
|---|:--------:|------|-------|------------|--------|
| 1 | 🔴 | Review and approve the `infra/scaffold` PR (harness, shared grader module, scripts, CI, README skeleton). | Owner | none | Waiting |
| 2 | 🔴 | Create the private GitHub repo and confirm the remote URL (`origin` still points to the URL named earlier). | Owner | none | Waiting |
| 3 | 🔴 | Parallel sessions: another agent session is working in the same folder on `infra/terraform-harness` (commit `49abac7`). Decide who owns the Terraform suite so the two sessions stop sharing one working tree (use `git worktree`). | Owner | none | Waiting |
| 4 | 🟡 | Delete the stray empty file `AGENTS.md.txt` in the repo root (not created by the agent; `package_zip.py` would include it). | Owner | none | Waiting |
| 5 | 🟡 | Rebuild `scripts/organizer_shingles.sha256` from the original organizer source files. The current hashes come from reformatted Markdown copies, so some runs of words differ from the originals. | Owner | none | Waiting |
| 6 | 🟡 | Fill `config/models.toml` (model IDs, `enabled = true`) and `config/prices.toml`; Meta Muse stays disabled until endpoint, fixed ID and temperature control are supplied. | Owner | none | Waiting |
| 7 | 🟡 | Confirm the portfolio URL in the README (`https://agustindiazcano.com` responds; LinkedIn is `https://www.linkedin.com/in/agustindiazcano`). | Owner | none | Waiting |
| 8 | 🟡 | Confirm layout additions to `AGENTS.md`: `config/`, `tests/`, `graders/tools.py`, per-domain `domain.json` and `requirements-<domain>.txt`. | Owner | 1 | Waiting |
| 9 | 🟡 | Phase 2, Terraform: five tasks built and verified with Terraform 1.16.2 (see section below); PRs #1 to #6 open. | Agent | 1, 3 | Done, awaiting review |
| 10 | 🟡 | Phase 2, `first_success_race` (branch `task/llm_backends/first_success_race`): new grader (fresh child process per scenario, `-W error::RuntimeWarning`, stray-task and unretrieved-exception checks), reference, 8 wrong solutions, 3 correct alternatives, 20 clean runs, Python 3.11/3.12/3.13 comparison, reproduce each rationale item in `verification.txt`. | Agent | 1 | Not started |
| 11 | 🟡 | Check the provider adapters against the real SDKs during the owner's first pilot (adapters are tested with fakes only). | Owner | 6 | Not started |
| 12 | 🟢 | Phase 2 for `windfarm_qaoa`, `delivery_gates` and the rest of `llm_backends`, one `task/<domain>/<name>` branch per task. | Agent | 1 | Not started |
| 13 | 🟢 | Decide whether the optional `ephemerides` suite is built (needs offline verification and a fetch-at-setup ephemeris file under its licence). Currently excluded. | Owner | 9 | Not started |
| 14 | 🟢 | Pilot run with `--limit-trials 1`, then full trials (3 to 5 per task). Humans run models. | Owner | 6, 9, 10 | Not started |
| 15 | 🟢 | Owner review of every task, then set `reviewed_by_owner: true`. | Owner | 9, 10, 12 | Not started |
| 16 | ⚪ | Write the README TODO(owner) sections (expertise, results, cost, failure analysis, hot take, AI use). | Owner | 14 | Not started |
| 17 | ⚪ | Record the video (up to 5 min), fill in the description, build the ZIP with `scripts/package_zip.py`, upload before 2026-11-09 05:15 GMT. | Owner | 16 | Not started |

## Decisions already made

| Decision | Detail |
|----------|--------|
| Scope | Full battery of suites: `windfarm_qaoa`, `delivery_gates`, `llm_backends`, `terraform`. Astronomy only if it verifies offline and its data can be fetched legally. Shipped set decided after owner review and a pilot. |
| Repository | Private repo created by the owner. Push only to a remote the owner named and only after asking. |
| Terraform | Keep Terraform (BUSL, external tool), not OpenTofu. Version pinned in `.terraform-version`. Binary and providers never packaged. |
| Organizer files | Kept outside the repo in `../organizer-materials/`; `scripts/check_organizer_text.py` guards against copied text. |
| Shipping rule | A task ships only with `reviewed_by_owner: true`. |
| Models | IDs and prices empty in config. Meta Muse disabled. |
| Task format | Single-turn code-block deliverables executed on hidden inputs. |

## Terraform suite (branch `infra/terraform-harness` and five `task/terraform/*` branches)

| # | Priority | Item | Owner | Status |
|---|:--------:|------|-------|--------|
| T1 | 🔴 | Review and merge PR #1 (`infra/terraform-harness`, base `infra/scaffold`). | Owner | PR open |
| T2 | 🔴 | Review PRs #2 to #6 (five task branches, base `infra/terraform-harness`; retarget after T1 merges). | Owner | PRs open |
| T3 | 🔴 | Review each task and set `reviewed_by_owner: true` (all five are `false`). | Owner | Waiting |
| T4 | 🟡 | CI for the terraform domain: install Terraform 1.16.2 and build the offline mirror before pytest (else `EVAL_STRICT=1` fails by design). Not yet checked in `infra/scaffold` workflow. | Agent | Not started |
| T5 | 🟡 | Re-verify the documentation citations in the five `NOTES.md` (written from memory). | Agent / Owner | Not started |
| T6 | 🟡 | `setup_terraform_mirror.sh` uses `python3`, missing on Windows; equivalent command is in `tasks/terraform/README.md`. | Agent | Not started |
| T7 | 🟢 | Merge order: `infra/scaffold` first, then harness, then tasks (`.terraform-version` must match). | Owner | Waiting |

Done: five tasks (count_to_for_each, unknown_for_each_keys, create_before_destroy_chain, optional_defaults_sensitive, removed_import_migration), each with reference, grader, tests (3+ wrong, 2+ alternative correct, malformed, hostile) and `verification.txt`; agent context prompt in `tasks/terraform/AGENT_PROMPT.md`.
