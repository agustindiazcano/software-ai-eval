# Worktree cleanup audit

Date: 2026-11-04. Remote refs refreshed with `git fetch origin --prune`.

No branches were deleted, no commits were pushed, and no model calls were made.
Only clean checkouts with HEAD reachable from an origin branch and no ignored files other than Python or pytest caches were selected for removal.

## Removed or already absent

Nineteen checkouts were removed with `git worktree remove` without force.
Three entries from the initial inventory were already absent at the removal recheck; their disappearance was not performed by this cleanup command.
All 22 HEAD commits remain reachable from their corresponding remote branches.

| Checkout suffix | Branch | HEAD | Remote backup | Action |
|---|---|---|---|---|
| blind | `infra/blind-test` | `4ca267087f935fb2751aa395596e6a43850b9bdc` | `origin/infra/blind-test` | Removed |
| em | `task/delivery_gates/equivalent_mutant_exemptions` | `f70c32080ccd02982931c920515ef818c394fdc0` | `origin/task/delivery_gates/equivalent_mutant_exemptions` | Removed |
| iamev | `docs/iam-cloud-evidence` | `8ae7c214a4932b88e16f20385e276685e1bdd5e8` | `origin/docs/iam-cloud-evidence` | Removed |
| jc | `task/async_backends/judge_fails_closed` | `3645bb1f8057d43984f4785d0d6c6701a77e4125` | `origin/task/async_backends/judge_fails_closed` | Removed |
| mg | `task/delivery_gates/merge_gate_verdict` | `6e046d7bc0122efb3ba7d693c8ce105e03cc0c0f` | `origin/task/delivery_gates/merge_gate_verdict` | Removed |
| mr | `task/delivery_gates/mutation_report_validity` | `8acf69805ea86c21bb3349a32305c1672e08c6ee` | `origin/task/delivery_gates/mutation_report_validity` | Removed |
| nc | `task/delivery_gates/is_newer_commit` | `8b13b99bb106ba38a393b6af3213fed40edb0bee` | `origin/task/delivery_gates/is_newer_commit` | Removed |
| pc | `infra/precheck-allowed-names` | `3cbfa02d6e668081eced43d94d9a95a47dbbd008` | `origin/infra/precheck-allowed-names` | Removed |
| protocol | `infra/protocol` | `06312c0bf324f6b67decbedb5c65021161a7bdae` | `origin/infra/protocol` | Already absent at recheck |
| prov | `docs/provenance-table` | `0e90cfa2fca63d3c48a9edd8345e5267013212b7` | `origin/docs/provenance-table` | Removed |
| prov2 | `fix/provider-adapters-verified` | `804cce2f115fa4f3ceed3401fb4bc10f693fc436` | `origin/fix/provider-adapters-verified` | Removed |
| qc1 | `task/windfarm_qaoa/wake_qubo_from_latlon` | `70d90dd22763c1300e73f32c27f25e9d44449f2f` | `origin/task/windfarm_qaoa/wake_qubo_from_latlon` | Removed |
| qc2 | `task/windfarm_qaoa/qubo_to_ising` | `53fd810410f094a83fa691e3cc923e3f6784b8bf` | `origin/task/windfarm_qaoa/qubo_to_ising` | Removed |
| qc4 | `task/windfarm_qaoa/xy_mixer_circuit` | `f6213c8f502b1632153e96e5d6b4f271580c0e6f` | `origin/task/windfarm_qaoa/xy_mixer_circuit` | Removed |
| repro | `infra/repro-check` | `bd050a32a1cb59dc74c1d0ead9982d825c38bad1` | `origin/infra/repro-check` | Removed |
| rp | `task/async_backends/mcp_retry_policy` | `72db7e810b2cfdb49deef0ced1d8aab9b13f4406` | `origin/task/async_backends/mcp_retry_policy` | Removed |
| scaffold | `infra/scaffold` | `b3c6f1d59cb9035f0e8176bf80c5ca3342bc7edc` | `origin/infra/scaffold` | Already absent at recheck |
| state | `docs/state-after-integration` | `82176e5f24f56ce1f764e91c84f06edcd0347b3d` | `origin/docs/state-after-integration` | Already absent at recheck |
| style | `infra/style-check` | `199adf193c0568e6dbc2d75964578967a7edf400` | `origin/infra/style-check` | Removed |
| sub | `docs/submission-skeleton` | `09e3ea0564b85f163e4bd793a72960e9f0f35032` | `origin/docs/submission-skeleton` | Removed |
| tb | `task/async_backends/truncated_body_retry` | `fb54d2a79385fb2fa3992371240a7274827635d9` | `origin/task/async_backends/truncated_body_retry` | Removed |
| tfmirror | `infra/mirror-script-no-python3` | `b3eeb67055db9c5b80a4643573896db36d6511e2` | `origin/infra/mirror-script-no-python3` | Removed |

## Preserved

The primary checkout on `main` was preserved, including its untracked and ignored files.
Ten other checkouts were preserved because their HEAD was not reachable from any fetched origin branch.
This is a commit-history check, not proof that equivalent changes do not exist elsewhere.

| Checkout suffix | Branch | HEAD | Untracked files | Other local files |
|---|---|---|---|---|
| all | `infra/integrate-pending` | `f8eea31a2b80448b598325bc5007153f7cb6c204` | 52 | Ignored model configuration, Ignored dry-run outputs, Terraform mirror |
| cond | `feat/isolated-conditions` | `5497cdeca8230e30da7eea586570f6e546c23a48` | 10 | Ignored model configuration |
| crl | `task/async_backends/concurrent_rate_limiter` | `193b20ed53116f99c08a872eb1f975986a50f96d` | 0 | Caches only |
| dedent | `fix/extract-code-block-dedent` | `82e2f4614f1d78a0d004b8073e4e0895e7cf7c06` | 0 | Caches only |
| docs | `docs/framing` | `acf7b9949a8fb22838ca3833d43aec6cb4ff25dd` | 0 | Caches only |
| env | `feat/load-env-file` | `46cdf2e21eed8f2ed511013f1d7f80f6dabcfebc` | 11 | Ignored model configuration, Terraform mirror |
| models2 | `docs/model-facts` | `737efbde6ffbe9dc3098ed8eed711083e141a473` | 0 | Ignored model configuration, Ignored dry-run outputs |
| reg | `test/first-success-race-real-model-failures` | `f8eea31a2b80448b598325bc5007153f7cb6c204` | 0 | Caches only |
| timeouts | `fix/realistic-grader-timeouts` | `7969203f7379d539043068986224bad5bd2097a2` | 0 | Caches only |
| tools | `feat/tools-off-policy` | `fc2479cf2a86c6758c122a698672092669b1dc32` | 0 | Ignored model configuration |

Untracked files in `all`, `cond`, and `env` include results and transcripts. They were left in place.

Three additional sibling directories (`software-ai-eval-fsr`, `software-ai-eval-int`, `software-ai-eval-modelcfg`) contain `.git` files pointing to missing worktree metadata. `git rev-parse HEAD` fails there. They were preserved without changes because their local contents could not be checked against a valid index.

A separate `docs/worktree-cleanup` branch records this audit and the handoff updates.
No application code changed; verification consists of the Git inventory, commit reachability checks, file inventory, and final branch/worktree checks.

## Authorized publication follow-up

The owner authorized pushing outstanding committed work on 2026-11-04. Seventeen refs were published without force. The divergent `docs/framing` tip is backed up as `docs/next-session-handoff`. PR #16 integrates the pending changes against `main`.

After verifying those remote backups and repeating the clean-file checks, five more original checkouts were removed: `crl`, `dedent`, `docs`, `reg`, and `timeouts`. The temporary cleanup checkout was also removed; its branch and commit remain backed up remotely. In total, this session removed 24 of the original checkouts; three other initial entries were already absent at recheck.

The five remaining original feature checkouts (`all`, `cond`, `env`, `models2`, and `tools`) contain untracked results, transcripts, ignored model configuration, or dry-run outputs. Their committed history is now backed up remotely, but those local files remain uncommitted and must be preserved. The primary checkout and the three directories with broken metadata were left intact. The publication checkout remains available for the PR.
