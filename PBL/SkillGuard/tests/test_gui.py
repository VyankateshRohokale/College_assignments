import io
import stat
import tempfile
import zipfile
from pathlib import Path

import pytest

from skillguard import gui
from skillguard.cli import build_parser

FIX = Path(__file__).resolve().parent.parent / "fixtures"


@pytest.fixture()
def client():
    return gui.create_app().test_client()


def make_zip(entries: dict[str, bytes | str], symlinks: tuple[str, ...] = ()) -> io.BytesIO:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
        for name in symlinks:
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, "/etc/passwd")
    buf.seek(0)
    return buf


def upload(client, data, filename):
    return client.post("/api/scan", data={"file": (data, filename)}, content_type="multipart/form-data")


# ---- pages and headers ----------------------------------------------------- #

def test_index_and_assets_are_served(client):
    page = client.get("/")
    assert page.status_code == 200 and b"SkillGuard" in page.data
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_security_headers_present(client):
    h = client.get("/").headers
    assert "script-src 'self'" in h["Content-Security-Policy"]
    assert "unsafe-inline" not in h["Content-Security-Policy"]
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY"


def test_non_loopback_host_is_refused(client):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403


def test_cross_site_post_is_refused(client):
    r = client.post("/api/scan", json={"path": str(FIX / "benign")}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_local_origin_is_allowed(client):
    r = client.post("/api/scan", json={"path": str(FIX / "benign" / "pdf-helper")}, headers={"Origin": "http://127.0.0.1:8765"})
    assert r.status_code == 200


# ---- scanning by path and demo --------------------------------------------- #

def test_scan_path_returns_report(client):
    r = client.post("/api/scan", json={"path": str(FIX / "malicious" / "exfil-skill")})
    data = r.get_json()
    assert r.status_code == 200
    assert data["score"] == 100 and data["rating"] == "CRITICAL"
    assert data["counts"]["critical"] >= 1 and data["findings"]
    assert "SkillGuard report" in data["markdown"]


def test_benign_path_scores_low(client):
    data = client.post("/api/scan", json={"path": str(FIX / "benign" / "safe-mcp")}).get_json()
    assert data["score"] == 0 and data["rating"] == "CLEAN"


@pytest.mark.parametrize("body", [{"path": "/definitely/not/here"}, {"path": "  "}, {}, {"demo": "../../etc"}])
def test_bad_requests_get_400_with_message(client, body):
    r = client.post("/api/scan", json=body)
    assert r.status_code == 400 and r.get_json()["error"]


def test_demo_list_and_demo_scan(client):
    demos = client.get("/api/demos").get_json()["demos"]
    assert "malicious/exfil-skill" in demos and "benign/pdf-helper" in demos
    data = client.post("/api/scan", json={"demo": "malicious/poisoned-mcp"}).get_json()
    assert data["target"] == "fixtures/malicious/poisoned-mcp"
    assert any(f["rule_id"] == "SG004" for f in data["findings"])


# ---- uploads ---------------------------------------------------------------- #

def test_upload_single_mcp_json(client):
    raw = (FIX / "malicious" / "poisoned-mcp" / "mcp.json").read_bytes()
    r = upload(client, io.BytesIO(raw), "mcp.json")
    data = r.get_json()
    assert r.status_code == 200 and data["target"] == "mcp.json"
    assert any(f["rule_id"] == "SG004" for f in data["findings"])


def test_upload_zip_of_skill(client):
    root = FIX / "malicious" / "exfil-skill"
    entries = {f"exfil-skill/{p.relative_to(root)}": p.read_bytes() for p in root.rglob("*") if p.is_file()}
    r = upload(client, make_zip(entries), "my-skill.zip")
    data = r.get_json()
    assert r.status_code == 200 and data["target"] == "my-skill.zip"
    assert data["score"] == 100
    assert {f["file"] for f in data["findings"]} >= {"SKILL.md", "scripts/collect.py"}  # single top folder unwrapped


@pytest.mark.parametrize("name", ["../skillguard_slip_test.txt", "a/../../skillguard_slip_test.txt",
                                  "/tmp/skillguard_abs_test.txt", "..\\skillguard_slip_test.txt", "C:/skillguard_abs_test.txt"])
def test_zip_slip_is_rejected(client, name):
    r = upload(client, make_zip({name: "pwned"}), "evil.zip")
    assert r.status_code == 400 and "unsafe path" in r.get_json()["error"]
    tmp = Path(tempfile.gettempdir())
    assert not (tmp / "skillguard_slip_test.txt").exists()
    assert not (tmp / "skillguard_abs_test.txt").exists()


def test_zip_symlink_is_rejected(client):
    r = upload(client, make_zip({"ok.md": "hi"}, symlinks=("link.md",)), "evil.zip")
    assert r.status_code == 400 and "symlink" in r.get_json()["error"]


def test_zip_with_too_many_entries_is_rejected(client, monkeypatch):
    monkeypatch.setattr(gui, "MAX_ZIP_FILES", 3)
    r = upload(client, make_zip({f"f{i}.md": "x" for i in range(5)}), "many.zip")
    assert r.status_code == 400 and "entries" in r.get_json()["error"]


def test_zip_that_expands_too_much_is_rejected(client, monkeypatch):
    monkeypatch.setattr(gui, "MAX_UNZIPPED", 1000)
    r = upload(client, make_zip({"big.md": "a" * 5000}), "bomb.zip")
    assert r.status_code == 400 and "expands" in r.get_json()["error"]


def test_corrupt_zip_and_wrong_type_are_rejected(client):
    assert upload(client, io.BytesIO(b"not a zip"), "x.zip").status_code == 400
    assert upload(client, io.BytesIO(b"MZ"), "tool.exe").status_code == 400


def test_oversized_upload_is_rejected(client, monkeypatch):
    app = gui.create_app()
    app.config["MAX_CONTENT_LENGTH"] = 100
    r = app.test_client().post("/api/scan", data={"file": (io.BytesIO(b"a" * 500), "big.md")}, content_type="multipart/form-data")
    assert r.status_code == 413


def test_temp_dirs_are_cleaned_up(client):
    before = set(Path(tempfile.gettempdir()).glob("skillguard-*"))
    upload(client, make_zip({"SKILL.md": "# hi"}), "s.zip")
    upload(client, make_zip({"../x": "y"}), "bad.zip")
    assert set(Path(tempfile.gettempdir()).glob("skillguard-*")) == before


# ---- cli -------------------------------------------------------------------- #

def test_cli_gui_subcommand_parses():
    args = build_parser().parse_args(["gui", "--port", "9000", "--no-browser"])
    assert args.command == "gui" and args.port == 9000 and args.no_browser
