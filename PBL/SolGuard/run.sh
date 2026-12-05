#!/usr/bin/env bash
# Start the SolGuard web GUI. Creates .venv and installs dependencies on first run.
#   ./run.sh                 -> opens http://127.0.0.1:8765
#   ./run.sh --port 9000     -> any `solguard gui` option works
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Python 3.10+ is required but '$PYTHON' was not found. Install it from https://www.python.org/downloads/" >&2
  exit 1
fi
if [ ! -d .venv ]; then
  echo "Creating virtual environment in .venv ..."
  "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
. .venv/bin/activate
if ! python -c "import solguard, flask, sklearn" >/dev/null 2>&1; then
  echo "Installing dependencies (first run only, needs internet) ..."
  pip install -q -e ".[dev]"
fi
exec solguard gui "$@"
