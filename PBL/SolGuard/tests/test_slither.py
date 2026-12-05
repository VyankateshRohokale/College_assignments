import json

from solguard.findings import Finding
from solguard.slither_xcheck import annotate, parse_slither_json, run_slither

RAW = json.dumps(
    {
        "results": {
            "detectors": [
                {
                    "check": "reentrancy-eth",
                    "elements": [
                        {"type": "function", "name": "withdraw(uint256)", "source_mapping": {"filename_relative": "src/EtherBank.sol", "lines": [14, 15, 16, 17]}}
                    ],
                },
                {"check": "naming-convention", "elements": []},
            ]
        }
    }
)


def _finding(id_, line, fn):
    return Finding(id_, "t", "high", "samples/EtherBank.sol", line, "EtherBank", fn, "d", "f")


def test_parse_and_annotate():
    parsed = parse_slither_json(RAW)
    assert parsed == [{"check": "reentrancy-eth", "file": "EtherBank.sol", "function": "withdraw(uint256)", "lines": [14, 15, 16, 17]}]
    hit, miss = _finding("SG001", 17, "withdraw"), _finding("SG003", 17, "withdraw")
    assert annotate([hit, miss], parsed) == 1
    assert hit.slither == "confirmed" and miss.slither == "not reported"


def test_run_slither_absent(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert run_slither("x.sol") is None
