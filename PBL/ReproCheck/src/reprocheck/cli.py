from __future__ import annotations

import argparse
import sys
import tempfile
import zipfile
from pathlib import Path

from . import __version__
from .report import RENDERERS
from .scanner import scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="reprocheck",
                                     description="Check a Python research project for things that stop others reproducing it.")
    parser.add_argument("--version", action="version", version=f"reprocheck {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan", help="scan a project folder, a .py / .ipynb file or a .zip")
    s.add_argument("path")
    s.add_argument("--format", choices=sorted(RENDERERS), default="text")
    s.add_argument("--min-score", type=int, metavar="N",
                   help="exit with status 1 if the reproducibility score is below N (useful in CI)")
    g = sub.add_parser("gui", help="start the local web GUI (127.0.0.1 only)")
    g.add_argument("--port", type=int, default=8765)
    g.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    return parser


def _run_gui(args: argparse.Namespace) -> int:
    try:
        from .gui import run
    except ImportError:
        print("reprocheck: the GUI needs Flask. Install it with:  pip install -e \".[gui]\"", file=sys.stderr)
        return 2
    try:
        run(port=args.port, open_browser=not args.no_browser)
    except OSError as err:
        print(f"reprocheck: cannot start the GUI on port {args.port} ({err}). Try --port 8800.", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "gui":
        return _run_gui(args)
    path = Path(args.path)
    if not path.exists():
        print(f"reprocheck: no such path: {path}", file=sys.stderr)
        return 2
    if path.is_file() and path.suffix.lower() == ".zip":
        from .safezip import safe_extract_zip, unwrap_single_dir      # shared with the GUI
        with tempfile.TemporaryDirectory(prefix="reprocheck-") as tmp:
            try:
                with zipfile.ZipFile(path) as zf:
                    safe_extract_zip(zf, Path(tmp))
            except (zipfile.BadZipFile, ValueError) as err:
                print(f"reprocheck: cannot read zip: {err}", file=sys.stderr)
                return 2
            result = scan(unwrap_single_dir(Path(tmp)))
            result.target = str(path)
    else:
        result = scan(path)
    sys.stdout.write(RENDERERS[args.format](result))
    if args.min_score is not None and result.score < args.min_score:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
