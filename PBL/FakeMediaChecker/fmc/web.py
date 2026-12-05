"""Local Flask UI. Binds to 127.0.0.1 only (see cli.cmd_serve); nothing leaves the machine.

Upload safety: extension allow-list, 80 MB cap, content check (the bytes must really decode as an
image/video), client file names never touch the disk, temp files are deleted immediately, Host/Origin
checks block cross-site and DNS-rebinding requests, and the reference folder is fixed at start-up.
"""
from __future__ import annotations

import base64
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlparse

import cv2
from flask import Flask, jsonify, render_template, request

from . import analyzer
from . import signals as S

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
ALLOWED = IMAGE_EXT | analyzer.VIDEO_EXT
MAX_BYTES = 80 * 1024 * 1024
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}


def _b64(arr, ext: str) -> str | None:
    if arr is None:
        return None
    ok, buf = cv2.imencode(ext, cv2.cvtColor(arr, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return base64.b64encode(buf.tobytes()).decode() if ok else None


def _payload(rep) -> dict:
    """Report plus the two images the page shows side by side (base64 JPEG)."""
    d = rep.to_dict()
    d["heatmap_jpeg_base64"] = _b64(rep.heatmap, ".jpg")
    d["preview_jpeg_base64"] = _b64(rep.preview, ".jpg")
    return d


def create_app(reference_dir: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES
    index = S.ReferenceIndex(reference_dir) if reference_dir else None

    @app.before_request
    def guard():
        host = request.host.rsplit(":", 1)[0] if not request.host.startswith("[") else request.host.split("]")[0] + "]"
        if host not in LOCAL_HOSTS:
            return jsonify(error="local access only"), 403
        origin = request.headers.get("Origin")
        if request.method == "POST" and origin and (urlparse(origin).hostname or "") not in {"127.0.0.1", "localhost", "::1"}:
            return jsonify(error="cross-site request refused"), 403

    def run(upload):
        ext = Path(upload.filename or "").suffix.lower()
        if ext not in ALLOWED:
            return None, ("Unsupported file type. Use JPG, PNG, WebP, BMP, TIFF or a common video format.", 415)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / f"{uuid.uuid4().hex}{ext}"   # never trust the client's file name
            upload.save(path)
            try:
                return analyzer.analyze(path, index), None
            except analyzer.AnalysisError as e:
                # Never show internal exception text (it can contain Python object reprs).
                if "frames" in str(e):
                    return None, ("No video frames could be read from this file. Try a different video.", 422)
                return None, ("This file is not a valid image or video. Choose a JPG, PNG, WebP, BMP, TIFF or common video file.", 422)
            except Exception:
                return None, ("This file could not be analysed. It may be damaged. Try another file.", 422)

    def page(**kw):
        ctx = dict(reference=bool(index), boot=None, error=None)
        ctx.update(kw)
        return render_template("index.html", **ctx)

    @app.get("/")
    def home():
        return page()

    @app.post("/")
    def analyze_form():
        f = request.files.get("file")
        if not f or not f.filename:
            return page(error="Choose a file first."), 400
        rep, err = run(f)
        if err:
            return page(error=err[0]), err[1]
        return page(boot=_payload(rep))

    @app.post("/api/analyze")
    def api():
        f = request.files.get("file")
        if not f:
            return jsonify(error="missing 'file'"), 400
        rep, err = run(f)
        if err:
            return jsonify(error=err[0]), err[1]
        return jsonify(_payload(rep))

    @app.errorhandler(413)
    def too_big(_e):
        return jsonify(error="File is larger than 80 MB."), 413

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; "
                                                   "style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'")
        if request.endpoint != "static":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    return app
