#!/usr/bin/env bash
# Start the SkillGuard web GUI. Creates .venv and installs on first run.
# Usage: ./run.sh [--port 8800] [--no-browser]
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1 || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "SkillGuard needs Python 3.10 or newer (found: $("$PY" --version 2>&1 || echo none))." >&2
  echo "Install Python 3, or run with PYTHON=/path/to/python3.x ./run.sh" >&2
  exit 1
fi

[ -x .venv/bin/python ] || "$PY" -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate
if ! python -c 'import skillguard, flask, sklearn, yaml' >/dev/null 2>&1; then
  echo "Installing SkillGuard (first run only)..."
  python -m pip install --quiet --upgrade pip
  python -m pip install --quiet -e ".[gui]"
fi

exec skillguard gui "$@"
