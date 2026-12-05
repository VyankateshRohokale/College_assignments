"""Local web GUI: a small Flask app around scanner.scan().

Security model (the scanned content is untrusted, and so is any web page open in your browser):
  * binds to 127.0.0.1 only; requests whose Host or Origin is not loopback are refused (blocks DNS
    rebinding and cross-site form posts);
  * uploads are size-limited and zips are extracted by hand with path, symlink, file-count and
    total-size checks (no zip-slip, no zip bombs);
  * the page renders findings with textContent only and ships a strict Content-Security-Policy.
"""

from __future__ import annotations

import shutil
import stat
import tempfile
import threading
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

from .report import render_md
from .scanner import CONFIG_EXT, MD_EXT, SCRIPT_EXT, scan

WEB_DIR = Path(__file__).parent / "web"
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"  # only present in a source checkout

LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}
MAX_UPLOAD = 20 * 1024 * 1024        # request body
MAX_UNZIPPED = 50 * 1024 * 1024      # total bytes written when extracting
MAX_ZIP_FILES = 2000
UPLOAD_EXT = MD_EXT | SCRIPT_EXT | CONFIG_EXT | {".zip"}

CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


class UploadError(ValueError):
    """The upload or request is not acceptable (reported to the user as HTTP 400)."""


def safe_extract_zip(zf: zipfile.ZipFile, dest: Path) -> None:
    """Extract zf into dest, refusing anything that could escape dest or exhaust the disk."""
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_FILES:
        raise UploadError(f"zip has more than {MAX_ZIP_FILES} entries")
    if sum(i.file_size for i in infos) > MAX_UNZIPPED:
        raise UploadError(f"zip expands to more than {MAX_UNZIPPED // (1024 * 1024)} MB")

    root = dest.resolve()
    written = 0
    for info in infos:
        name = info.filename
        parts = name.replace("\\", "/").split("/")
        if parts[0] == "__MACOSX" or parts[-1] == ".DS_Store":
            continue
        if name.startswith(("/", "\\")) or ".." in parts or (len(name) > 1 and name[1] == ":"):
            raise UploadError(f"unsafe path in zip: {name!r}")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise UploadError(f"symlink in zip is not allowed: {name!r}")
        target = (root / name).resolve()
        if not target.is_relative_to(root):
            raise UploadError(f"unsafe path in zip: {name!r}")
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            # Copy in chunks and count real bytes: a zip header can lie about file_size.
            while chunk := src.read(64 * 1024):
                written += len(chunk)
                if written > MAX_UNZIPPED:
                    raise UploadError("zip expands to too much data")
                out.write(chunk)


def _demos() -> dict[str, Path]:
    if not FIXTURES.is_dir():
        return {}
    return {f"{d.parent.name}/{d.name}": d
            for kind in ("malicious", "benign") if (FIXTURES / kind).is_dir()
            for d in sorted((FIXTURES / kind).iterdir())}


def _unwrap_single_dir(root: Path) -> Path:
    entries = [p for p in root.iterdir() if p.name != "__MACOSX"]
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else root


def _scan_upload(storage, tmp: Path):
    name = secure_filename(storage.filename or "")
    ext = Path(name).suffix.lower()
    if not name or ext not in UPLOAD_EXT:
        raise UploadError("unsupported file type; upload a .zip, SKILL.md, MCP .json, or a script/config file")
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
    return scan(_unwrap_single_dir(extracted)), name


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(WEB_DIR), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD

    @app.before_request
    def only_local_requests():
        if urlparse("//" + request.host).hostname not in {h.strip("[]") for h in LOOPBACK}:
            abort(403)
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).hostname not in {h.strip("[]") for h in LOOPBACK}:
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

    @app.get("/api/demos")
    def api_demos():
        return jsonify(demos=list(_demos()))

    @app.post("/api/scan")
    def api_scan():
        tmp = Path(tempfile.mkdtemp(prefix="skillguard-"))
        try:
            if "file" in request.files:
                result, shown = _scan_upload(request.files["file"], tmp)
                result.target = shown
            else:
                body = request.get_json(silent=True) or {}
                if body.get("demo"):
                    demo = _demos().get(str(body["demo"]))
                    if demo is None:
                        raise UploadError("unknown demo")
                    result = scan(demo)
                    result.target = f"fixtures/{body['demo']}"
                else:
                    raw = str(body.get("path", "")).strip()
                    if not raw:
                        raise UploadError("enter a folder or file path, or upload something")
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
    print(f"SkillGuard GUI running at {url}  (local only; press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
