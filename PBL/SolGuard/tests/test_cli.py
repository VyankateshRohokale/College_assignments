import json
from pathlib import Path

import pytest

from solguard.cli import main

ROOT = Path(__file__).resolve().parent.parent
VULN = str(ROOT / "samples" / "vulnerable")
SAFE = str(ROOT / "samples" / "safe")
BANK = str(ROOT / "samples" / "vulnerable" / "EtherBank.sol")


def test_text_report(capsys):
    assert main(["scan", BANK]) == 0
    out = capsys.readouterr().out
    assert "[HIGH] SG001 Reentrancy" in out and "EtherBank.sol:17" in out and "Suggested code:" in out
    assert "ML:" in out and "Scanned 1 file(s)" in out


def test_json_report_is_valid(capsys):
    main(["scan", VULN, "--format", "json"])
    d = json.loads(capsys.readouterr().out)
    assert d["files_scanned"] == 10 and d["summary"]["high"] >= 8
    f = d["findings"][0]
    assert {"id", "severity", "file", "line", "description", "fix", "snippet", "ml_score"} <= set(f)


def test_markdown_report(capsys):
    main(["scan", BANK, "--format", "md", "--no-ml"])
    out = capsys.readouterr().out
    assert out.startswith("# SolGuard report") and "```solidity" in out and "| high | SG001" in out


def test_fail_on_and_exit_codes(capsys):
    assert main(["scan", VULN, "--fail-on", "high", "--format", "json"]) == 1
    assert main(["scan", SAFE, "--fail-on", "info"]) == 0
    assert main(["scan", "no/such/path.sol"]) == 2
    capsys.readouterr()


def test_min_severity_and_no_snippets(capsys):
    main(["scan", BANK, "--min-severity", "high", "--format", "json", "--no-ml"])
    d = json.loads(capsys.readouterr().out)
    assert {f["severity"] for f in d["findings"]} == {"high"}
    main(["scan", BANK, "--no-snippets", "--no-ml"])
    assert "Suggested code" not in capsys.readouterr().out


def test_output_file(tmp_path, capsys):
    out = tmp_path / "r.json"
    main(["scan", BANK, "--format", "json", "-o", str(out)])
    assert json.loads(out.read_text())["findings"]
    assert capsys.readouterr().out == ""


def test_slither_flag_without_slither(monkeypatch, capsys):
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert main(["scan", BANK, "--slither", "--no-ml"]) == 0
    assert "Slither is not installed" in capsys.readouterr().out


def test_detectors_and_evaluate_commands(capsys):
    assert main(["detectors"]) == 0
    assert "SG010" in capsys.readouterr().out
    assert main(["evaluate"]) == 0
    out = capsys.readouterr().out
    assert "rule-based detectors only" in out and "leave-one-template-out" in out


def test_directory_scan_skips_non_sol(tmp_path, capsys):
    (tmp_path / "a.txt").write_text("not solidity")
    (tmp_path / "b.sol").write_text("pragma solidity 0.8.20; contract B {}")
    assert main(["scan", str(tmp_path), "--no-ml"]) == 0
    assert "Scanned 1 file(s): no findings" in capsys.readouterr().out
