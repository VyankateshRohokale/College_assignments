#!/usr/bin/env bash
# Scan the bundled fixtures from the command line: two malicious, three benign.
# Usage: ./run_demo.sh
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate
if ! python -c 'import skillguard, sklearn, yaml' >/dev/null 2>&1; then
  echo "Installing SkillGuard (first run only)..."
  python -m pip install --quiet --upgrade pip
  python -m pip install --quiet -e ".[gui]"
fi

line() { printf '\n%s\n' "=============================================================="; }

echo "SkillGuard demo: summary of every bundled fixture"
line
for dir in fixtures/malicious/* fixtures/benign/*; do
  printf '%-34s ' "$dir"
  skillguard scan "$dir" | sed -n '2p' | cut -c1-90
done

line
echo "Full report for the malicious skill (fixtures/malicious/exfil-skill):"
skillguard scan fixtures/malicious/exfil-skill | head -n 40
echo "... (use --format json or md for the full report)"

line
echo "CI behaviour: --fail-on high returns exit code 1 for the malicious skill, 0 for the clean one."
set +e
skillguard scan fixtures/malicious/exfil-skill --fail-on high >/dev/null; echo "malicious/exfil-skill -> exit $?"
skillguard scan fixtures/benign/safe-mcp --fail-on high >/dev/null;       echo "benign/safe-mcp       -> exit $?"
set -e
line
echo "Done. For the visual version run ./run.sh"
