from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .models import RANK
from .report import RENDERERS
from .scanner import scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skillguard", description="Scan AI agent skills and MCP configs for security risks.")
    parser.add_argument("--version", action="version", version=f"skillguard {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan", help="scan a skill folder, MCP config or file")
    s.add_argument("path")
    s.add_argument("--format", choices=sorted(RENDERERS), default="text")
    s.add_argument("--fail-on", choices=["low", "medium", "high", "critical"],
                   help="exit with status 1 if any finding is at or above this severity")
    g = sub.add_parser("gui", help="start the local web GUI (127.0.0.1 only)")
    g.add_argument("--port", type=int, default=8765)
    g.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    return parser


def _run_gui(args: argparse.Namespace) -> int:
    try:
        from .gui import run
    except ImportError:
        print("skillguard: the GUI needs Flask. Install it with:  pip install -e \".[gui]\"", file=sys.stderr)
        return 2
    try:
        run(port=args.port, open_browser=not args.no_browser)
    except OSError as err:
        print(f"skillguard: cannot start the GUI on port {args.port} ({err}). Try --port 8800.", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "gui":
        return _run_gui(args)
    path = Path(args.path)
    if not path.exists():
        print(f"skillguard: no such path: {path}", file=sys.stderr)
        return 2
    result = scan(path)
    sys.stdout.write(RENDERERS[args.format](result))
    if args.fail_on and any(RANK[f.severity] >= RANK[args.fail_on] for f in result.findings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
