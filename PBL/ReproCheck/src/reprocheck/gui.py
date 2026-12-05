"""Local web GUI: a small Flask app around scanner.scan().

Security model (the project being checked is untrusted, and so is any web page open in your browser):
  * binds to 127.0.0.1 only; requests whose Host or Origin is not loopback are refused (blocks DNS
    rebinding and cross-site form posts);
  * uploads are size-limited and zips are extracted by hand with path, symlink, file-count and
    total-size checks (no zip-slip, no zip bombs);
  * the checked code is only parsed, never executed;
  * the page renders findings with textContent only and ships a strict Content-Security-Policy.
"""

from __future__ import annotations

import shutil
import tempfile
import threading
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

from .models import RULES
from .report import render_md
from .safezip import UploadError, safe_extract_zip, unwrap_single_dir
from .scanner import scan

WEB_DIR = Path(__file__).parent / "web"
SAMPLES = Path(__file__).resolve().parents[2] / "samples"      # only present in a source checkout

LOOPBACK = {"127.0.0.1", "localhost", "::1"}
MAX_UPLOAD = 20 * 1024 * 1024        # request body
UPLOAD_EXT = {".zip", ".py", ".ipynb"}

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

SAMPLE_LABELS = {
    "clean_study": "Clean study",
    "nearly_ok": "Nearly there",
    "notebook_hidden_state": "Notebook with hidden state",
    "messy_lab": "Messy lab code",
}


def _samples() -> dict[str, Path]:
    if not SAMPLES.is_dir():
        return {}
    return {d.name: d for d in sorted(SAMPLES.iterdir()) if d.is_dir()}


def _scan_upload(storage, tmp: Path):
    name = secure_filename(storage.filename or "")
    ext = Path(name).suffix.lower()
    if not name or ext not in UPLOAD_EXT:
        raise UploadError("unsupported file type; upload a .zip of your project, a .py script or a .ipynb notebook")
    saved = tmp / name
    storage.save(saved)
    if ext != ".zip":
        return scan(saved), name
    try:
        with zipfile.ZipFile(saved) as zf:
            extracted = tmp / "unzipped"
            extracted.mkdir()
            safe_extract_zip(zf, extracted)
    except zipfile.BadZipFile:
        raise UploadError("that file is not a valid zip archive") from None
    return scan(unwrap_single_dir(extracted)), name


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(WEB_DIR), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD

    @app.before_request
    def only_local_requests():
        if urlparse("//" + request.host).hostname not in LOOPBACK:
            abort(403)
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).hostname not in LOOPBACK:
            abort(403)

    @app.after_request
    def secure_headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(UploadError)
    def bad_request(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error=f"upload is larger than {MAX_UPLOAD // (1024 * 1024)} MB"), 413

    @app.get("/")
    def index():
        return send_from_directory(WEB_DIR, "index.html")

    @app.get("/favicon.ico")
    def favicon():
        return "", 204

    @app.get("/api/rules")
    def api_rules():
        return jsonify(rules=[{"id": r.rule_id, "severity": r.severity, "title": r.title, "what": r.what,
                               "why": r.why, "fix": r.fix, "family": r.family} for r in RULES.values()])

    @app.get("/api/samples")
    def api_samples():
        return jsonify(samples=[{"id": k, "label": SAMPLE_LABELS.get(k, k)} for k in _samples()])

    @app.post("/api/scan")
    def api_scan():
        tmp = Path(tempfile.mkdtemp(prefix="reprocheck-"))
        try:
            if "file" in request.files:
                result, shown = _scan_upload(request.files["file"], tmp)
                result.target = shown
            else:
                body = request.get_json(silent=True) or {}
                if body.get("sample"):
                    sample = _samples().get(str(body["sample"]))
                    if sample is None:
                        raise UploadError("unknown sample")
                    result = scan(sample)
                    result.target = f"samples/{body['sample']}"
                else:
                    raw = str(body.get("path", "")).strip()
                    if not raw:
                        raise UploadError("enter a project folder path, or upload a file")
                    path = Path(raw).expanduser()
                    if not path.exists():
                        raise UploadError(f"no such path: {raw}")
                    result = scan(path)
            return jsonify({**result.to_dict(), "markdown": render_md(result)})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    return app


def run(port: int = 8765, open_browser: bool = True) -> None:
    app = create_app()
    url = f"http://127.0.0.1:{port}/"
    print(f"ReproCheck GUI running at {url}  (local only; press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
