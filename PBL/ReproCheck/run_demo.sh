#!/usr/bin/env bash
# Scan the four bundled sample projects from the terminal and show how --min-score behaves in CI.
# Usage: ./run_demo.sh
set -uo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate
python -c 'import reprocheck, yaml' >/dev/null 2>&1 || { python -m pip install --quiet --upgrade pip; python -m pip install --quiet -e ".[dev]"; }

for s in clean_study nearly_ok notebook_hidden_state messy_lab; do
  echo "=============================================================="
  echo " samples/$s"
  echo "=============================================================="
  reprocheck scan "samples/$s" | head -24
  echo
done

echo "=============================================================="
echo " Using the score as a gate (--min-score 90):"
for s in clean_study nearly_ok notebook_hidden_state messy_lab; do
  reprocheck scan "samples/$s" --min-score 90 >/dev/null
  echo "  samples/$s -> exit code $?   (0 = passes, 1 = below 90)"
done
