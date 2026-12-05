"""CLI exit codes and the local web GUI: routes, headers, upload safety."""

import io
import json
import stat
import zipfile

import pytest

from conftest import GOOD, SAMPLES, write

from reprocheck.cli import main
from reprocheck.gui import MAX_UPLOAD, create_app


# ------------------------------------------------------------------ CLI
def test_cli_text_json_and_markdown(capsys):
    assert main(["scan", str(SAMPLES / "messy_lab")]) == 0
    assert "Reproducibility score: 23/100" in capsys.readouterr().out
    assert main(["scan", str(SAMPLES / "messy_lab"), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["score"] == 23
    assert main(["scan", str(SAMPLES / "messy_lab"), "--format", "md"]) == 0
    assert capsys.readouterr().out.startswith("# ReproCheck report")


def test_cli_exit_codes(capsys):
    assert main(["scan", str(SAMPLES / "clean_study"), "--min-score", "90"]) == 0
    assert main(["scan", str(SAMPLES / "messy_lab"), "--min-score", "90"]) == 1
    assert main(["scan", "/no/such/path"]) == 2
    assert "no such path" in capsys.readouterr().err


def test_cli_scans_a_zip(tmp_path, capsys):
    z = tmp_path / "p.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for name, text in GOOD.items():
            zf.writestr(f"proj/{name}", text)
    assert main(["scan", str(z), "--format", "json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["score"] == 100 and d["target"] == str(z)


def test_cli_refuses_a_malicious_zip(tmp_path, capsys):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../escape.py", "x = 1\n")
    assert main(["scan", str(z)]) == 2
    assert not (tmp_path.parent / "escape.py").exists()


# ------------------------------------------------------------------ GUI
@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def make_zip(entries) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for item in entries:
            if isinstance(item, zipfile.ZipInfo):
                zf.writestr(item, "x")
            else:
                zf.writestr(*item)
    return buf.getvalue()


def upload(client, name, data):
    return client.post("/api/scan", data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")


def test_index_and_security_headers(client):
    r = client.get("/")
    assert r.status_code == 200 and b"ReproCheck" in r.data
    csp = r.headers["Content-Security-Policy"]
    assert "default-src 'none'" in csp and "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_page_has_no_inline_script_or_external_resources(client):
    html = client.get("/").data.decode()
    assert "<script>" not in html and "style=" not in html
    assert "http://" not in html and "https://" not in html.replace("https://www.", "")   # nothing is fetched from outside


def test_non_local_host_and_origin_are_refused(client):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
    r = client.post("/api/scan", json={"sample": "messy_lab"}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_rules_and_samples_endpoints(client):
    rules = client.get("/api/rules").get_json()["rules"]
    assert len(rules) == 21 and {"id", "title", "what", "why", "fix", "family", "severity"} <= set(rules[0])
    ids = {s["id"] for s in client.get("/api/samples").get_json()["samples"]}
    assert ids == {"clean_study", "nearly_ok", "notebook_hidden_state", "messy_lab"}


def test_scan_sample_and_path(client):
    d = client.post("/api/scan", json={"sample": "messy_lab"}).get_json()
    assert d["score"] == 23 and d["markdown"].startswith("# ReproCheck report")
    d = client.post("/api/scan", json={"path": str(SAMPLES / "nearly_ok")}).get_json()
    assert d["score"] == 88


@pytest.mark.parametrize("body, text", [
    ({"path": "/no/such/folder"}, "no such path"),
    ({"path": "   "}, "enter a project folder path"),
    ({"sample": "nope"}, "unknown sample"),
    ({}, "enter a project folder path"),
])
def test_bad_requests_are_400_with_a_message(client, body, text):
    r = client.post("/api/scan", json=body)
    assert r.status_code == 400 and text in r.get_json()["error"]


def test_upload_py_and_notebook(client):
    r = upload(client, "m.py", b"import random\nrandom.random()\n")
    assert r.status_code == 200 and r.get_json()["target"] == "m.py" and r.get_json()["single_file"]
    nb = json.dumps({"cells": [{"cell_type": "code", "execution_count": None, "source": ["x = 1\n"], "metadata": {}, "outputs": []}],
                     "metadata": {}, "nbformat": 4, "nbformat_minor": 5}).encode()
    r = upload(client, "n.ipynb", nb)
    assert r.status_code == 200 and "RC040" in {f["rule_id"] for f in r.get_json()["findings"]}


def test_upload_zip_with_a_project_folder_inside(client):
    entries = [(f"proj/{k}", v) for k, v in GOOD.items()]
    r = upload(client, "proj.zip", make_zip(entries))
    assert r.status_code == 200 and r.get_json()["score"] == 100


def test_upload_rejects_unsupported_type_and_bad_zip(client):
    assert upload(client, "notes.txt", b"hello").status_code == 400
    r = upload(client, "x.zip", b"this is not a zip")
    assert r.status_code == 400 and "not a valid zip" in r.get_json()["error"]


def test_zip_slip_is_rejected(client, tmp_path):
    for name in ("../escape.py", "a/../../escape.py", "/abs/escape.py", "C:/win/escape.py"):
        r = upload(client, "evil.zip", make_zip([(name, "x = 1\n")]))
        assert r.status_code == 400, name
        assert "unsafe path" in r.get_json()["error"]


def test_zip_symlink_entry_is_rejected(client):
    info = zipfile.ZipInfo("link.py")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    r = upload(client, "evil.zip", make_zip([info]))
    assert r.status_code == 400 and "symlink" in r.get_json()["error"]


def test_zip_with_too_many_entries_is_rejected(client):
    r = upload(client, "many.zip", make_zip([(f"f{i}.py", "x = 1\n") for i in range(2001)]))
    assert r.status_code == 400 and "entries" in r.get_json()["error"]


def test_zip_bomb_is_rejected(client, monkeypatch):
    monkeypatch.setattr("reprocheck.safezip.MAX_UNZIPPED", 1000)
    r = upload(client, "bomb.zip", make_zip([("big.py", "x = 1\n" * 1000)]))
    assert r.status_code == 400 and "expands" in r.get_json()["error"]


def test_oversized_upload_is_413(client):
    r = upload(client, "big.py", b"#" * (MAX_UPLOAD + 10))
    assert r.status_code == 413


def test_uploaded_code_is_not_executed(client, tmp_path):
    marker = tmp_path / "ran.txt"
    code = f"open({str(marker)!r}, 'w').write('boom')\n".encode()
    assert upload(client, "evil.py", code).status_code == 200
    assert not marker.exists()
