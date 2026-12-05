"""fmc command line: analyze | serve | train | demo."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import analyzer


def _print_report(rep: analyzer.Report) -> None:
    print(f"\nManipulation likelihood: {rep.score:.0f}/100  -  {rep.verdict}")
    if rep.model_probability is not None:
        print(f"Synthetic-data model probability: {rep.model_probability:.2f} (secondary, see README)")
    print(f"{'signal':<34}{'score':>7}{'weight':>8}{'contrib':>9}")
    for s in rep.signals:
        sc = "n/a" if s.score is None else f"{s.score:.2f}"
        print(f"{s.label:<34}{sc:>7}{s.weight:>8.2f}{s.contribution:>9.3f}")
        print(f"    {s.detail}")
    for n in rep.notes:
        print(f"  note: {n}")
    print(f"\n{analyzer.DISCLAIMER}")


def cmd_analyze(a) -> int:
    try:
        rep = analyzer.analyze(a.file, a.reference, use_model=not a.no_model, n_frames=a.frames)
    except (analyzer.AnalysisError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.heatmap:
        png = rep.heatmap_png()
        if png:
            Path(a.heatmap).write_bytes(png)
    if a.json:
        print(json.dumps(rep.to_dict(), indent=2))
    else:
        _print_report(rep)
        if a.heatmap:
            print(f"Heat map written to {a.heatmap}")
    return 0


def cmd_serve(a) -> int:
    from .web import create_app
    app = create_app(a.reference)
    print(f"FakeMediaChecker UI on http://127.0.0.1:{a.port}  (localhost only; Ctrl+C to stop)")
    app.run(host="127.0.0.1", port=a.port, debug=False)
    return 0


def cmd_train(a) -> int:
    from . import model
    out = model.train(a.n)
    print(json.dumps(out, indent=2))
    return 0


def cmd_demo(a) -> int:
    from . import synth
    out = Path(a.out)
    expect = synth.write_demo_set(out)
    print(f"Demo images in {out}/  (reference folder: {out}/reference)\n")
    print(f"{'file':<28}{'score':>6}  verdict   [what to expect]")
    for name, why in expect:
        rep = analyzer.analyze_image(out / name, reference=out / "reference")
        png = rep.heatmap_png()
        if png:
            (out / f"{Path(name).stem}_heatmap.png").write_bytes(png)
        print(f"{name:<28}{rep.score:>6.0f}  {rep.verdict}   [{why}]")
    print("\nHeat maps saved next to the images. Scores are heuristic; see README for measured accuracy.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fmc", description="Offline image/video manipulation-likelihood checker.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("analyze", help="analyse an image or video file")
    p.add_argument("file")
    p.add_argument("--reference", metavar="DIR", help="folder of known/original images for offline matching")
    p.add_argument("--heatmap", metavar="PNG", help="write the heat-map overlay here")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--no-model", action="store_true", help="skip the optional ML model")
    p.add_argument("--frames", type=int, default=8, help="frames to sample from a video")
    p.set_defaults(fn=cmd_analyze)
    p = sub.add_parser("serve", help="start the local web UI (127.0.0.1 only)")
    p.add_argument("--port", type=int, default=5000)
    p.add_argument("--reference", metavar="DIR")
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("train", help="train the optional model on synthetic images")
    p.add_argument("-n", type=int, default=100, help="images per tamper type")
    p.set_defaults(fn=cmd_train)
    p = sub.add_parser("demo", help="generate synthetic samples and analyse them")
    p.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "fmc_demo"))
    p.set_defaults(fn=cmd_demo)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
