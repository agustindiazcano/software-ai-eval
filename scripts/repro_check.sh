#!/usr/bin/env bash
# Clean-room reproduction of the submission ZIP. Usage: scripts/repro_check.sh dist/submission.zip [--full]
# Static checks always; --full adds a fresh venv, the pinned install, pytest -q and an offline --regrade.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=python; fi
fi
exec "$PY" scripts/repro_check.py "$@"
