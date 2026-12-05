#!/usr/bin/env bash
# One-command demo: analyses the bundled sample images in the terminal, then opens the GUI with the
# sample reference folder loaded so you can drag the sample images in.
#   ./run_demo.sh            (NO_BROWSER=1 to skip opening a browser, PORT=8080 to change the port)
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-5000}"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
# shellcheck disable=SC1091
. .venv/bin/activate
if ! python -c "import fmc, flask, cv2, sklearn, PIL" 2>/dev/null; then
  pip install -q --upgrade pip
  pip install -q -e .
fi
echo "=== Terminal demo on the bundled sample images ==="
fmc demo --out samples
echo
echo "=== GUI: upload any file from ./samples (reference folder: ./samples/reference) ==="
if [ -z "${NO_BROWSER:-}" ]; then
  ( sleep 2
    if command -v open >/dev/null 2>&1; then open "http://127.0.0.1:${PORT}"
    elif command -v xdg-open >/dev/null 2>&1; then xdg-open "http://127.0.0.1:${PORT}"
    fi ) >/dev/null 2>&1 &
fi
exec fmc serve --port "$PORT" --reference samples/reference
