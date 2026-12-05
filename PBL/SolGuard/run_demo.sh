#!/usr/bin/env bash
# Command-line demo: scan every bundled sample and show a summary.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
[ -d .venv ] || "$PYTHON" -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate
python -c "import solguard, flask, sklearn" >/dev/null 2>&1 || pip install -q -e ".[dev]"

echo "=== 1/3  Vulnerable samples (expect findings) ==="
solguard scan samples/vulnerable --no-snippets || true
echo
echo "=== 2/3  Safe samples (expect: no findings) ==="
solguard scan samples/safe
echo
echo "=== 3/3  Full detail for one contract, including the patched code ==="
solguard scan samples/vulnerable/EtherBank.sol
echo
echo "Next: ./run.sh opens the graphical interface."
