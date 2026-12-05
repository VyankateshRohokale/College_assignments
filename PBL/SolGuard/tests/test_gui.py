import json
from pathlib import Path

import pytest

from solguard.cli import build_parser
from solguard.gui import app as gui

ROOT = Path(__file__).resolve().parent.parent
BANK = (ROOT / "samples" / "vulnerable" / "EtherBank.sol").read_text()
SAFE = (ROOT / "samples" / "safe" / "SafeBank.sol").read_text()


@pytest.fixture()
def client():
    return gui.create_app().test_client()


def post(client, path, **payload):
    return client.post(path, json=payload)


def test_binds_to_loopback_only():
    assert gui.HOST == "127.0.0.1"


def test_index_and_static_assets(client):
    r = client.get("/")
    assert r.status_code == 200 and b"SolGuard" in r.data
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200
    assert client.get("/static/nope.js").status_code == 404


def test_sample_listing_and_fetch(client):
    d = client.get("/api/samples").get_json()
    ids = {s["id"] for s in d["samples"]}
    assert len(ids) == 14 and "vulnerable/EtherBank.sol" in ids and "safe/SafeBank.sol" in ids
    r = client.get("/api/samples/vulnerable/EtherBank.sol").get_json()
    assert "contract EtherBank" in r["source"]


def test_sample_fetch_rejects_unknown_and_traversal(client):
    assert client.get("/api/samples/vulnerable/Missing.sol").status_code == 404
    assert client.get("/api/samples/vulnerable/..%2F..%2Fpyproject.toml").status_code == 404
    r = client.get("/api/samples/..%2F/pyproject.toml", follow_redirects=True)
    assert r.status_code == 404 and b"[project]" not in r.data


def test_scan_reentrancy_with_ml(client):
    r = post(client, "/api/scan", source=BANK, filename="EtherBank.sol")
    assert r.status_code == 200
    d = r.get_json()
    f = d["findings"][0]
    assert f["id"] == "SG001" and f["severity"] == "high" and f["line"] == 17
    assert 0 <= f["ml_score"] <= 1 and f["ml_verdict"] in ("likely", "unlikely")
    assert f["fix"] and f["snippet"] and d["summary"]["high"] >= 1 and d["ml_used"] is True
    assert d["file"] == "EtherBank.sol"


def test_scan_without_ml(client):
    d = post(client, "/api/scan", source=BANK, use_ml=False).get_json()
    assert d["ml_used"] is False and all(f["ml_score"] is None for f in d["findings"])


def test_scan_safe_contract_is_clean(client):
    d = post(client, "/api/scan", source=SAFE).get_json()
    assert d["findings"] == [] and sum(d["summary"].values()) == 0


def test_scan_survives_garbage_input(client):
    r = post(client, "/api/scan", source="}}} contract {{{ function ((( ;;; \x00")
    assert r.status_code == 200


def test_filename_is_sanitized(client):
    d = post(client, "/api/scan", source=BANK, filename="../../etc/<b>passwd.sol").get_json()
    assert "/" not in d["file"] and "<" not in d["file"]


@pytest.mark.parametrize("payload", [{}, {"source": ""}, {"source": "   \n"}, {"source": 42}])
def test_scan_rejects_bad_payloads(client, payload):
    r = client.post("/api/scan", json=payload)
    assert r.status_code == 400 and "error" in r.get_json()


def test_scan_requires_json(client):
    assert client.post("/api/scan", data="source=x", content_type="text/plain").status_code == 400
    assert client.post("/api/scan", data="source=x", content_type="application/x-www-form-urlencoded").status_code == 400


def test_scan_rejects_oversized_source(client):
    r = post(client, "/api/scan", source="a" * (gui.MAX_SOURCE_BYTES + 1))
    assert r.status_code == 413


def test_non_local_host_header_is_refused(client):
    r = client.get("/", headers={"Host": "evil.example.com"})
    assert r.status_code == 403
    r = client.post("/api/scan", json={"source": BANK}, headers={"Host": "evil.example.com:8765"})
    assert r.status_code == 403
    assert client.get("/", headers={"Host": "127.0.0.1:8765"}).status_code == 200
    assert client.get("/", headers={"Host": "localhost:8765"}).status_code == 200


def test_export_json(client):
    r = post(client, "/api/export?format=json", source=BANK, filename="EtherBank.sol")
    assert r.status_code == 200 and r.mimetype == "application/json"
    assert "attachment" in r.headers["Content-Disposition"] and "solguard-report.json" in r.headers["Content-Disposition"]
    d = json.loads(r.data)
    assert d["tool"] == "solguard" and d["findings"][0]["id"] == "SG001"


def test_export_markdown(client):
    r = post(client, "/api/export?format=md", source=BANK)
    assert r.status_code == 200 and r.mimetype == "text/markdown"
    text = r.data.decode()
    assert text.startswith("# SolGuard report") and "```solidity" in text and "SG001" in text


def test_export_rejects_unknown_format(client):
    assert post(client, "/api/export?format=pdf", source=BANK).status_code == 400


def test_cli_registers_gui_command():
    args = build_parser().parse_args(["gui", "--port", "9000", "--no-browser"])
    assert args.port == 9000 and args.no_browser is True and callable(args.func)


def test_security_headers_keep_the_page_self_contained(client):
    r = client.get("/")
    csp = r.headers["Content-Security-Policy"]
    assert "default-src 'none'" in csp and "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "http" not in csp  # no external origin is ever allowed
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["Referrer-Policy"] == "no-referrer"
    html = r.data.decode()
    assert "<script src=\"/static/app.js\">" in html and " style=\"" not in html  # nothing inline
    assert "http://" not in html.replace("http://www.w3.org", "") and "https://" not in html
