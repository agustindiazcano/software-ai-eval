# PENDING

Open work for the eval repository. Update this file every time a task finishes (see `AGENTS.md`).

Legend: 🔴 blocking/urgent, 🟡 next, 🟢 later, ⚪ backlog. Owner = who must act.

## Open tasks

| # | Priority | Task | Owner | Depends on | Status |
|---|:--------:|------|-------|------------|--------|
| 1 | 🔴 | Review the work merged into `main` (PR #13 integrated scaffold, protocol, model config, Terraform suite, first_success_race, dry-run outputs). Reviews pending: protocol, model config, every task. | Owner | none | Waiting |
| 2 | 🔴 | Review each task (`REVIEW.md`, `NOTES.md`) and set `reviewed_by_owner: true`: first_success_race and the five Terraform tasks. All are `false`. | Owner | none | Waiting |
| 3 | 🟢 | Terraform task F (Google IAM, static, python-hcl2): built, `task/terraform/least_privilege_deployer_iam`, merged into the harness and brought into this branch. Permission names checked against Google documentation on 2026-11-01; the operations 403 and the act-as 403 were reproduced in a real project the same day (branch `docs/iam-cloud-evidence`, NOTES.md and prompt.md updated, grader unchanged). The `gcloud beta run worker-pools deploy` 403 was also reproduced. Artifact Registry is not established. | Agent | none | Done, review pending |
| 9 | 🟡 | Terraform: six tasks (five run Terraform, one is static) with references, graders, tests and `verification.txt`. Documentation citations re-checked on 2026-11-01. Remaining: set `reviewed_by_owner` after review. | Agent / Owner | 2 | Citations done |
| 10 | 🟡 | `first_success_race` merged to `main`: grader, reference, 3 alternatives, 8 wrong, 20/20 clean runs. Open: Python 3.11/3.13 results of CI job `async-python-versions`. | Owner | 2 | Merged, review open |
| 9a | 🟡 | Protocol (`docs/EVAL_PROTOCOL.md`, `--pilot/--final/--regrade`, tables, statistics) merged to `main`. Owner review pending. | Owner | 1 | Merged, review open |
| 9b | 🟡 | Model config and adapters merged to `main`. Unverified against provider docs: run `scripts/check_models.py`. | Owner | 1 | Merged, review open |
| 4 | 🟡 | Delete the stray empty file `AGENTS.md.txt` in the repo root (not created by the agent; `package_zip.py` would include it). | Owner | none | Waiting |
| 5 | 🟡 | Rebuild `scripts/organizer_shingles.sha256` from the original organizer source files. The current hashes come from reformatted Markdown copies, so some runs of words differ from the originals. | Owner | none | Waiting |
| 6 | 🟡 | Fill `config/models.yaml` (model IDs, prices, `enabled = true`); Meta Muse stays disabled until endpoint, fixed ID and temperature control are supplied. | Owner | none | Waiting |
| 7 | 🟡 | Confirm the portfolio URL in the README (`https://agustindiazcano.com` responds; LinkedIn is `https://www.linkedin.com/in/agustindiazcano`). | Owner | none | Waiting |
| 8 | 🟡 | Confirm layout additions to `AGENTS.md`: `config/`, `tests/`, `graders/tools.py`, per-domain `domain.json` and `requirements-<domain>.txt`. | Owner | 1 | Waiting |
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

## Terraform suite

| # | Priority | Item | Owner | Status |
|---|:--------:|------|-------|--------|
| T1 | 🟢 | Merge order and CI: done. PRs #1 to #13 are merged; the mirror script is executable and the terraform CI job builds the mirror. | Done | Done |
| T2 | 🔴 | Set `reviewed_by_owner: true` per task after review (see item 2); six Terraform tasks, all `false`. | Owner | Waiting |
| T3 | 🟢 | Documentation citations in the `NOTES.md` files re-checked on 2026-11-01. One correction: the docs do not state that `moved` addresses must be constant; verified by running Terraform instead (`init` rejects expressions). | Agent | Done |
| T4 | 🟢 | `scripts/setup_terraform_mirror.sh` no longer needs python3 (version read with tr and sed); `tests/test_setup_terraform_mirror.py` covers matching and mismatching versions with a fake terraform. | Agent | Done |
| T5 | 🟢 | Delete merged remote branches and local worktrees (`software-ai-eval-*`). | Owner / Agent | Not started |
| T6 | 🟡 | Real pilot (`run_eval.py --domain terraform --limit-trials 1 --include-unreviewed`, then `--confirm`) needs the owner's API keys in `.env` and model IDs in `config/models.toml` (empty and disabled). The dry run passes in both fake modes for all six tasks. | Owner | Waiting |
| T7 | 🟢 | The terraform domain now needs `python-hcl2==8.1.4` and `lark==1.3.1` (`requirements-terraform.txt`); `domain.json` lists module `hcl2`, so a machine without it skips the whole domain. | Agent | Done |

Context prompt for agents working on the suite: `tasks/terraform/AGENT_PROMPT.md`.
