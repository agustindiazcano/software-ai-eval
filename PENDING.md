# PENDING

Open work for the eval repository. Update this file every time a task finishes (see `AGENTS.md`).

Legend: 🔴 blocking/urgent, 🟡 next, 🟢 later, ⚪ backlog. Owner = who must act.

## Open tasks

| # | Priority | Task | Owner | Depends on | Status |
|---|:--------:|------|-------|------------|--------|
| 1 | 🔴 | Review and approve the `infra/scaffold` PR (harness, shared grader module, scripts, CI, README skeleton). | Owner | none | Waiting |
| 2 | 🔴 | Create the private GitHub repo and confirm the remote URL (`origin` still points to the URL named earlier). | Owner | none | Waiting |
| 3 | 🟢 | Terraform suite is owned by the other agent session (it holds the Terraform data and harness: `infra/terraform-harness`, `task/terraform/*`). This session does not build Terraform tasks. Both sessions use separate git worktrees. | Other agent | none | Decided by owner |
| 4 | 🟡 | Delete the stray empty file `AGENTS.md.txt` in the repo root (not created by the agent; `package_zip.py` would include it). | Owner | none | Waiting |
| 5 | 🟡 | Rebuild `scripts/organizer_shingles.sha256` from the original organizer source files. The current hashes come from reformatted Markdown copies, so some runs of words differ from the originals. | Owner | none | Waiting |
| 6 | 🟡 | Fill `config/models.toml` (model IDs, `enabled = true`) and `config/prices.toml`; Meta Muse stays disabled until endpoint, fixed ID and temperature control are supplied. | Owner | none | Waiting |
| 7 | 🟡 | Confirm the portfolio URL in the README (`https://agustindiazcano.com` responds; LinkedIn is `https://www.linkedin.com/in/agustindiazcano`). | Owner | none | Waiting |
| 8 | 🟡 | Confirm layout additions to `AGENTS.md`: `config/`, `tests/`, `graders/tools.py`, per-domain `domain.json` and `requirements-<domain>.txt`. | Owner | 1 | Waiting |
| 9 | 🟡 | Phase 2, Terraform: five tasks built and verified with Terraform 1.16.2 (see section below); PRs #1 to #6 open. | Agent | 1, 3 | Done, awaiting review |
| 10 | 🟡 | Phase 2, `first_success_race` (branch `task/async_backends/first_success_race`): new grader (fresh child process per scenario, `-W error::RuntimeWarning`, stray-task and unretrieved-exception checks), reference, 8 wrong solutions, 3 correct alternatives, 20 clean runs, Python 3.11/3.12/3.13 comparison, reproduce each rationale item in `verification.txt`. | Agent | 1 | Not started |
| 9a | 🟡 | Branch `infra/protocol` (brief: `docs/briefs/protocol.md`): `docs/EVAL_PROTOCOL.md`, `--pilot/--final/--regrade`, retries, truncation, manifest and freeze, `summarize.py` tables T1 to T6, `select_transcripts.py`, bootstrap/McNemar/permutation tests, package script must ship transcripts and results. | Agent | 1 | Not started |
| 9b | 🟡 | Branch `infra/model-config` (brief: `docs/briefs/model_config.md`): YAML config, five provider adapters with no sampling parameters, effort mapping, budget guard, `scripts/check_models.py`. Needs a YAML dependency pinned and licence-checked. | Agent | 1 | Not started |
| 9c | 🟡 | Owner: confirm model IDs, prices and sampling rules on official pages (`docs/RUN_DECISIONS.md` section 9 lists what is unverified). | Owner | none | Waiting |
| 11 | 🟡 | Check the provider adapters against the real SDKs during the owner's first pilot (adapters are tested with fakes only). | Owner | 6 | Not started |
| 12 | 🟢 | Phase 2 for `windfarm_qaoa`, `delivery_gates` and the rest of `async_backends`, one `task/<domain>/<name>` branch per task. | Agent | 1 | Not started |
| 13 | 🟢 | Decide whether the optional `ephemerides` suite is built (needs offline verification and a fetch-at-setup ephemeris file under its licence). Currently excluded. | Owner | 9 | Not started |
| 14 | 🟢 | Pilot run with `--limit-trials 1`, then full trials (3 to 5 per task). Humans run models. | Owner | 6, 9, 10 | Not started |
| 15 | 🟢 | Owner review of every task, then set `reviewed_by_owner: true`. | Owner | 9, 10, 12 | Not started |
| 18 | 🟡 | 6.1 Blind test per task: `scripts/blind_packet.py` (packet = prompt + visible environment only) and `scripts/blind_grade.py` (offline, real graders). Owner gives packets to other AIs and saves answers in `blind/<task>/<solver>.txt`. Acceptance: a test proves a packet holds nothing outside solver-visible files. Starts after the first tasks have passing graders. Purpose is to find ambiguity, never to tune difficulty. | Agent, then owner | first tasks | Not started |
| 19 | 🟡 | 6.2 Clean-room reproduction: `scripts/repro_check.sh` (unzip, fresh venv, pinned install, `pytest -q`, `--regrade`, regenerate tables and compare with shipped `results/SUMMARY.md`, size/video/secret/path checks, runtime) plus a CI job on the packaged ZIP. Acceptance: nonzero exit on a broken ZIP (missing file, changed hash, planted secret), zero on a good one. Needs the protocol PR; rerun on the final ZIP. | Agent | 9a | Not started |
| 20 | 🟡 | 6.3 Provenance: one row per task in `PROVENANCE.md` (task, origin, reference, what was taken, date) and `scripts/gen_provenance_table.py` for the README table. Acceptance: table matches `PROVENANCE.md`, script fails when a task has no row. Dependencies listed from `pip-licenses`. Can start now. | Agent | scaffold | Not started |
| 21 | 🟡 | 6.4 Submission skeleton in `docs/submission/`: `README_SKELETON.md` (eleven sections, each marked auto-generated or owner-written), `VIDEO_OUTLINE.md`, `DESCRIPTION.md`, `CHECKLIST.md`. Acceptance: no claims about results, every owner section marked TODO. Can start now. | Agent | scaffold | Not started |
| 22 | 🟢 | Owner actions from the handoff: fill `config/models.yaml`, run `check_models.py` and the pilot, review every `REVIEW.md`, run the blind tests, verify prices and sampling rules on official pages, write the owner README sections, re-read the event page and rules on 8 Nov, check the video link opens without permission and has audio. | Owner | various | Waiting |
| 23 | 🟡 | Style pass: no em dashes, no emojis and none of the banned words in shipped files (README, PROVENANCE, NOTES, REVIEW, task prompts, `docs/EVAL_PROTOCOL.md`). Add a check script to CI. | Agent | none | Not started |
| 16 | ⚪ | Write the README TODO(owner) sections (expertise, results, cost, failure analysis, hot take, AI use). | Owner | 14 | Not started |
| 17 | ⚪ | Record the video (up to 5 min), fill in the description, build the ZIP with `scripts/package_zip.py`, upload before 2026-11-09 05:15 GMT. | Owner | 16 | Not started |

## Decisions already made

| Decision | Detail |
|----------|--------|
| Scope | Full battery of suites: `windfarm_qaoa`, `delivery_gates`, `async_backends`, `terraform`. Astronomy only if it verifies offline and its data can be fetched legally. Shipped set decided after owner review and a pilot. |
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
| T4 | 🟡 | CI terraform job: already installs Terraform and builds the mirror; it failed only because `scripts/setup_terraform_mirror.sh` was committed without the executable bit (fixed in this merge). Watch the next run. | Agent | Fixed, verifying |
| T5 | 🟡 | Re-verify the documentation citations in the five `NOTES.md` (written from memory). | Agent / Owner | Not started |
| T6 | 🟡 | `setup_terraform_mirror.sh` uses `python3`, missing on Windows; equivalent command is in `tasks/terraform/README.md`. | Agent | Not started |
| T7 | 🟢 | Merge order: `infra/scaffold` first, then harness, then tasks (`.terraform-version` must match). | Owner | Waiting |
| T8 | 🔴 | Review PR for `task/terraform/least_privilege_deployer_iam` (sixth task, static: parses HCL with python-hcl2, no Terraform run; base `infra/terraform-harness`) and set `reviewed_by_owner: true` when approved. | Owner | Branch pushed, PR to open |
| T9 | 🟡 | Real pilot (`run_eval.py ... --limit-trials 1`) needs the owner's keys and model IDs in `config/models.toml` (empty and disabled). Dry run of the terraform domain passes in both fake modes (branch `infra/terraform-dry-run-outputs` adds the fake outputs the dry run needs). | Owner | Waiting |
| T10 | 🟡 | Task 6 depends on `python-hcl2==8.1.4` and `lark==1.3.1` (`requirements-terraform.txt`); `tasks/terraform/domain.json` now requires module `hcl2`, so a machine without it skips the whole terraform domain. | Agent | Done in the task branch |

Done: five tasks (count_to_for_each, unknown_for_each_keys, create_before_destroy_chain, optional_defaults_sensitive, removed_import_migration), each with reference, grader, tests (3+ wrong, 2+ alternative correct, malformed, hostile) and `verification.txt`; agent context prompt in `tasks/terraform/AGENT_PROMPT.md`.
