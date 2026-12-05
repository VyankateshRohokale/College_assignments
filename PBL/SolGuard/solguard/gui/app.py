"""Local web GUI: a thin Flask layer over the scanner.

It only ever listens on 127.0.0.1, rejects requests whose Host header is not local (DNS-rebinding
guard), accepts JSON only on the POST routes (so a web page on another site cannot submit to it
without a CORS preflight), and caps the request size. Nothing is stored and nothing leaves the machine.
"""
from __future__ import annotations

import re
import threading
import webbrowser
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .. import __version__
from ..report import render, severity_counts
from ..scanner import ScanResult, scan_source, sort_findings

HOST = "127.0.0.1"
DEFAULT_PORT = 8765  # 5000 is taken by AirPlay Receiver on recent macOS
MAX_SOURCE_BYTES = 256 * 1024
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
STATIC_DIR = Path(__file__).resolve().parent / "static"
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
EXPORTS = {"json": ("application/json", "solguard-report.json"), "md": ("text/markdown", "solguard-report.md")}


def list_samples() -> list[dict]:
    out = []
    for group in ("vulnerable", "safe"):
        for p in sorted((SAMPLES_DIR / group).glob("*.sol")):
            out.append({"id": f"{group}/{p.name}", "group": group, "name": p.name})
    return out


def _display_name(raw) -> str:
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(str(raw or "")).name)[:80]
    return name or "contract.sol"


def _scan_request() -> tuple[ScanResult, str]:
    """Validate the JSON body and run a scan. Used by both /api/scan and /api/export."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        abort(400, "Expected a JSON body with a 'source' field.")
    source = body.get("source")
    if not isinstance(source, str) or not source.strip():
        abort(400, "Paste or upload some Solidity source first.")
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        abort(413, f"Source is larger than {MAX_SOURCE_BYTES // 1024} KB.")
    name = _display_name(body.get("filename"))
    use_ml = bool(body.get("use_ml", True))
    res = ScanResult(files=[name], ml_used=use_ml)
    try:
        res.findings = sort_findings(scan_source(source, name, use_ml))
    except Exception as e:  # keep the UI alive on any analyzer surprise
        res.errors.append(f"analysis failed ({type(e).__name__}: {e})")
    return res, name


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = MAX_SOURCE_BYTES * 2  # JSON escaping overhead

    @app.before_request
    def _local_only():
        if request.host.rsplit(":", 1)[0] not in ALLOWED_HOSTS:
            abort(403, "SolGuard GUI only answers on localhost.")

    @app.after_request
    def _security_headers(resp: Response):
        # Everything the page needs is served from this origin, so nothing external can ever load.
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    @app.errorhandler(HTTPException)
    def _json_errors(e: HTTPException):
        return jsonify(error=e.description or e.name), e.code

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/static/<path:name>")
    def static_files(name: str):
        return send_from_directory(STATIC_DIR, name)

    @app.get("/api/samples")
    def samples():
        return jsonify(samples=list_samples(), version=__version__)

    @app.get("/api/samples/<group>/<name>")
    def sample_source(group: str, name: str):
        sid = f"{group}/{name}"
        if sid not in {s["id"] for s in list_samples()}:
            abort(404, "No such sample.")
        return jsonify(id=sid, source=(SAMPLES_DIR / group / name).read_text(encoding="utf-8"))

    @app.post("/api/scan")
    def scan():
        res, name = _scan_request()
        return jsonify(
            version=__version__,
            file=name,
            ml_used=res.ml_used,
            summary=severity_counts(res.findings),
            findings=[f.to_dict() for f in res.findings],
            errors=res.errors,
        )

    @app.post("/api/export")
    def export():
        fmt = request.args.get("format", "json")
        if fmt not in EXPORTS:
            abort(400, "format must be json or md.")
        res, _ = _scan_request()
        mime, filename = EXPORTS[fmt]
        return Response(
            render(res, fmt) + "\n",
            mimetype=mime,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return app


def run(port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    url = f"http://{HOST}:{port}/"
    if open_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    print(f"SolGuard GUI running at {url}  (Ctrl+C to stop)", flush=True)
    create_app().run(host=HOST, port=port, debug=False, threaded=True)
