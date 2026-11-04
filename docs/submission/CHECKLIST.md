# Pre-submission checklist

Tick each item yourself. Items marked (auto) have a command that checks them.

| # | Check | How | Done |
|---|-------|-----|------|
| 1 | Every reference solution passes its grader | `pytest -q` | [ ] |
| 2 | At least 3 wrong solutions per task fail, each in a different way | task test files | [ ] |
| 2 | Each task rejects three incorrect implementations with different failure modes | task test files | [ ] |
| 4 | Ambiguities found are reported, not resolved silently | `docs/ambiguities.md` | [ ] |
| 5 | Several trials per task, not one | `results/*.jsonl` | [ ] |
| 6 | I read the transcripts, not only the scores | `transcripts/` | [ ] |
| 7 | How to run is documented and works from a clean checkout | `scripts/repro_check.sh` on the ZIP | [ ] |
| 8 | Each shipped task has `reviewed_by_owner: true` | `docs/STATUS.md` | [ ] |
| 9 | ZIP is under 50 MB with no video (auto) | `python scripts/package_zip.py` | [ ] |
| 10 | No secrets or local absolute paths (auto) | `python scripts/scan_secrets.py` | [ ] |
| 11 | No organizer text copied (auto) | `python scripts/check_organizer_text.py check` | [ ] |
| 12 | Style rules hold (auto) | `python scripts/check_style.py` | [ ] |
| 13 | Prior work and AI use are disclosed | `PROVENANCE.md`, README section 11 | [ ] |
| 14 | Owner README sections are written (no TODO(owner) left) | search the README for `TODO` | [ ] |
| 15 | Video link opens without permission and has audio | open in a private window | [ ] |
| 16 | Description filled with real numbers | `DESCRIPTION.md` | [ ] |
| 17 | Event page and rules re-read on 8 Nov for changes | event page | [ ] |
| 18 | Upload before 2026-11-09 05:15 GMT | submission form | [ ] |
