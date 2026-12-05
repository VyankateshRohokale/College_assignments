import io

import pytest
from PIL import Image

from fmc.web import create_app


@pytest.fixture()
def client(demo):
    app = create_app(str(demo / "reference"))
    app.testing = True
    return app.test_client()


def upload(client, path, name=None, url="/", **kw):
    data = path.read_bytes() if hasattr(path, "read_bytes") else path
    return client.post(url, data={"file": (io.BytesIO(data), name or getattr(path, "name", "x.jpg"))},
                       content_type="multipart/form-data", **kw)


def test_home_page_and_security_headers(client):
    r = client.get("/")
    assert r.status_code == 200 and b"Drop a photo or video here" in r.data
    assert b"How it works" in r.data and b"Read this first" in r.data
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200


def test_form_post_attaches_report_for_the_page_to_render(client, demo):
    """The plain form post returns the page with the report embedded; app.js draws it."""
    r = upload(client, demo / "edited_clone.jpg")
    assert r.status_code == 200
    html = r.data.decode()
    for needle in ('id="boot"', "Copy-move", "Error Level Analysis", "Strong signs", "heatmap_jpeg_base64",
                   "preview_jpeg_base64", 'id="upload-form"'):
        assert needle in html, needle


def test_result_renderer_ships_the_new_ui(client):
    js = client.get("/static/app.js").data.decode()
    for needle in ("dl-html", "dl-json", "prefers-reduced-motion", "Why this score", "compare"):
        assert needle in js, needle
    css = client.get("/static/app.css").data.decode()
    assert "prefers-reduced-motion" in css and "https://" not in css and "http://" not in css


def test_api_returns_json(client, demo):
    r = upload(client, demo / "edited_clone.jpg", url="/api/analyze")
    d = r.get_json()
    assert r.status_code == 200 and 0 <= d["score"] <= 100
    assert {s["name"] for s in d["signals"]} == {"copy_move", "ela", "noise", "jpeg", "metadata", "reference"}
    assert d["heatmap_jpeg_base64"] and "Heuristic" in d["disclaimer"]


def test_reference_folder_used(client, demo):
    d = upload(client, demo / "edited_object_removed.jpg", url="/api/analyze").get_json()
    ref = next(s for s in d["signals"] if s["name"] == "reference")
    assert ref["score"] >= 0.8


def test_rejects_bad_extension(client):
    assert upload(client, b"MZ\x90\x00", "evil.exe").status_code == 415
    assert upload(client, b"<?php ?>", "x.php", url="/api/analyze").status_code == 415


def test_rejects_non_image_content_with_image_extension(client):
    assert upload(client, b"definitely not a jpeg", "fake.jpg").status_code == 422
    r = upload(client, b"definitely not a jpeg", "fake.jpg", url="/api/analyze")
    assert r.status_code == 422
    msg = r.get_json()["error"]
    assert "not a valid image or video" in msg
    assert "BytesIO" not in msg and "<" not in msg      # no Python object reprs in user-facing text


def test_missing_file(client):
    assert client.post("/", data={}, content_type="multipart/form-data").status_code == 400
    assert client.post("/api/analyze", data={}, content_type="multipart/form-data").status_code == 400


def test_size_limit(demo):
    app = create_app()
    app.config["MAX_CONTENT_LENGTH"] = 1024
    app.testing = True
    r = upload(app.test_client(), demo / "edited_clone.jpg", url="/api/analyze")
    assert r.status_code == 413


def test_client_filename_is_never_used(client, demo):
    r = upload(client, demo / "edited_clone.jpg", name="../../etc/passwd.jpg", url="/api/analyze")
    assert r.status_code == 200


def test_foreign_host_and_cross_site_post_refused(client, demo):
    assert client.get("/", base_url="http://evil.example").status_code == 403
    r = upload(client, demo / "edited_clone.jpg", url="/api/analyze", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_png_upload(client, demo):
    buf = io.BytesIO()
    Image.open(demo / "authentic_untouched.jpg").save(buf, "PNG")
    assert upload(client, buf.getvalue(), "a.png", url="/api/analyze").status_code == 200
