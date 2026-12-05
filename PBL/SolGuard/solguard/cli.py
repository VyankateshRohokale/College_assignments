"""Command line: solguard scan | evaluate | detectors | gui."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .detectors import DETECTOR_INFO
from .findings import RANK, SEVERITIES
from .report import render
from .scanner import scan_paths


def _scan(args: argparse.Namespace) -> int:
    try:
        res = scan_paths(args.paths, use_ml=not args.no_ml)
    except FileNotFoundError as e:
        print(f"solguard: {e}", file=sys.stderr)
        return 2
    if not res.files:
        print("solguard: no .sol files found", file=sys.stderr)
        return 2
    res.findings = [f for f in res.findings if RANK[f.severity] >= RANK[args.min_severity]]
    if args.confirmed_only and not args.no_ml:
        res.findings = [f for f in res.findings if f.ml_score is None or f.ml_verdict == "likely"]
    if args.slither:
        from .slither_xcheck import annotate, run_slither

        raw = run_slither(args.paths[0])
        if raw is None:
            res.slither_note = "Slither is not installed; skipped cross-check."
        else:
            n = annotate(res.findings, raw)
            res.slither_note = f"Slither cross-check: {n}/{len(res.findings)} findings also reported by Slither."
    text = render(res, args.format, snippets=not args.no_snippets)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        print(text)
    if args.fail_on and any(RANK[f.severity] >= RANK[args.fail_on] for f in res.findings):
        return 1
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    from .ml import evaluate

    rep = evaluate()
    if args.json:
        print(json.dumps(rep, indent=2))
        return 0
    d = rep["dataset"]
    print(
        f"Dataset: {d['samples']} samples from {d['templates']} templates "
        f"({d['vulnerable']} vulnerable / {d['safe']} safe), {d['features']} features"
    )
    print("\nPositive class = vulnerable function. Higher is better.\n")
    print(f"{'method':<44}{'precision':>10}{'recall':>8}{'f1':>7}{'acc':>7}")

    def row(name: str, m: dict) -> None:
        print(f"{name:<44}{m['precision']:>10.3f}{m['recall']:>8.3f}{m['f1']:>7.3f}{m['accuracy']:>7.3f}")

    row("rule-based detectors only", rep["rule_based_detectors"])
    for k, m in rep["cross_validation_group5"].items():
        row(f"ML {k} (5-fold grouped CV)", m)
    for k, m in rep["cross_validation_leave_one_template_out"].items():
        row(f"ML {k} (leave-one-template-out)", m)
    print("\n" + rep["note"])
    return 0


def _gui(args: argparse.Namespace) -> int:
    try:
        from .gui.app import run
    except ImportError:
        print("solguard: the GUI needs Flask. Install it with: pip install flask", file=sys.stderr)
        return 2
    try:
        run(port=args.port, open_browser=not args.no_browser)
    except OSError as e:
        print(f"solguard: cannot start on port {args.port} ({e}). Try: solguard gui --port {args.port + 1}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


def _detectors(_: argparse.Namespace) -> int:
    for id_, name, sev, desc in DETECTOR_INFO:
        print(f"{id_}  {name:<40} {sev:<12} {desc}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="solguard", description="ML-assisted vulnerability scanner for Solidity.")
    p.add_argument("--version", action="version", version=f"solguard {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="scan .sol files or directories")
    s.add_argument("paths", nargs="+", metavar="PATH")
    s.add_argument("--format", choices=["text", "json", "md"], default="text")
    s.add_argument("--min-severity", choices=SEVERITIES, default="info")
    s.add_argument("--fail-on", choices=SEVERITIES, help="exit 1 if a finding at this severity or above exists")
    s.add_argument("--no-ml", action="store_true", help="skip the ML confidence estimate")
    s.add_argument("--confirmed-only", action="store_true", help="hide findings the ML model rates unlikely")
    s.add_argument("--no-snippets", action="store_true", help="omit suggested code")
    s.add_argument("--slither", action="store_true", help="cross-check with Slither if installed")
    s.add_argument("-o", "--output", help="write the report to a file")
    s.set_defaults(func=_scan)

    e = sub.add_parser("evaluate", help="cross-validated precision/recall of the ML layer")
    e.add_argument("--json", action="store_true")
    e.set_defaults(func=_evaluate)

    g = sub.add_parser("gui", help="open the local web interface (127.0.0.1 only)")
    g.add_argument("--port", type=int, default=8765, help="port to listen on (default 8765)")
    g.add_argument("--no-browser", action="store_true", help="do not open a browser tab automatically")
    g.set_defaults(func=_gui)

    d = sub.add_parser("detectors", help="list detectors")
    d.set_defaults(func=_detectors)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
