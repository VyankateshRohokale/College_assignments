#!/usr/bin/env bash
# Start the FakeMediaChecker GUI: creates the virtual environment if needed, installs, opens the browser.
#   ./run.sh                       -> http://127.0.0.1:5000
#   PORT=8080 ./run.sh             -> another port
#   ./run.sh --reference DIR       -> also compare uploads with images in DIR (offline reverse search)
#   NO_BROWSER=1 ./run.sh          -> do not open a browser window
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-5000}"
if [ ! -d .venv ]; then
  echo "Creating virtual environment (.venv) ..."
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
. .venv/bin/activate
if ! python -c "import fmc, flask, cv2, sklearn, PIL" 2>/dev/null; then
  echo "Installing dependencies (first run only, needs internet) ..."
  pip install -q --upgrade pip
  pip install -q -e .
fi
if [ -z "${NO_BROWSER:-}" ]; then
  ( sleep 2
    if command -v open >/dev/null 2>&1; then open "http://127.0.0.1:${PORT}"
    elif command -v xdg-open >/dev/null 2>&1; then xdg-open "http://127.0.0.1:${PORT}"
    fi ) >/dev/null 2>&1 &
fi
exec fmc serve --port "$PORT" "$@"
