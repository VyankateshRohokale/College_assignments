from pathlib import Path

import pytest

from solguard.scanner import scan_paths, scan_source

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def ids(src, **kw):
    return sorted({f.id for f in scan_source(src, "t.sol", use_ml=False) if f.id != "SG009"})


def wrap(body, pragma="pragma solidity 0.8.20;", extra=""):
    return f"{pragma}\ncontract T {{\n{extra}\n{body}\n}}"


# --------------------------------------------------------------- per detector: positive / negative
CASES = [
    ("SG001", True, wrap("mapping(address=>uint) b; function w(uint a) public { (bool ok,) = msg.sender.call{value: a}(\"\"); require(ok); b[msg.sender] -= a; }")),
    ("SG001", False, wrap("mapping(address=>uint) b; function w(uint a) public { b[msg.sender] -= a; (bool ok,) = msg.sender.call{value: a}(\"\"); require(ok); }")),
    ("SG001", False, wrap("mapping(address=>uint) b; bool l; modifier nonReentrant(){ require(!l); l=true; _; l=false; } function w(uint a) public nonReentrant { (bool ok,) = msg.sender.call{value: a}(\"\"); require(ok); b[msg.sender] -= a; }")),
    ("SG001", True, wrap("mapping(address=>uint) c; function w(uint a) public { if (msg.sender.call.value(a)()) { c[msg.sender] -= a; } }", "pragma solidity 0.4.24;")),
    ("SG002", True, wrap("address o; function f(address n) public { require(tx.origin == o); o = n; }")),
    ("SG002", False, wrap("function f() public view returns (bool) { return tx.origin == msg.sender; }")),
    ("SG003", True, wrap("function f(address payable a) public { a.send(1); }")),
    ("SG003", True, wrap("function f(address a) public { (bool ok,) = a.call(\"\"); }")),
    ("SG003", False, wrap("function f(address a) public { (bool ok,) = a.call(\"\"); require(ok); }")),
    ("SG003", False, wrap("function f(address a) public { a.transfer(1); }")),
    ("SG004", True, wrap("function f(address t, bytes memory d) public { t.delegatecall(d); }")),
    ("SG004", True, wrap("address impl; function set(address a) public { impl = a; } fallback() external payable { impl.delegatecall(msg.data); }")),
    ("SG004", False, wrap("address immutable impl; fallback() external payable { impl.delegatecall(msg.data); }")),
    ("SG005", True, wrap("function k() public { selfdestruct(payable(msg.sender)); }")),
    ("SG005", True, wrap("mapping(address=>uint) b; function k() public { require(b[msg.sender] > 0); selfdestruct(payable(msg.sender)); }")),
    ("SG005", False, wrap("address owner; function k() public { require(msg.sender == owner); selfdestruct(payable(owner)); }")),
    ("SG005", False, wrap("function k() public onlyOwner { selfdestruct(payable(msg.sender)); }")),
    ("SG005", False, wrap("function k() internal { selfdestruct(payable(msg.sender)); }")),
    ("SG006", True, wrap("address owner; function s(address n) public { owner = n; }")),
    ("SG006", True, wrap("function d(address payable t) public { t.transfer(address(this).balance); }")),
    ("SG006", True, wrap("uint supply; mapping(address=>uint) b; function mint(address to, uint a) public { supply += a; b[to] += a; }")),
    ("SG006", False, wrap("address owner; function s(address n) public { require(msg.sender == owner); owner = n; }")),
    ("SG006", False, wrap("address owner; function s(address n) public onlyOwner { owner = n; }")),
    ("SG006", False, wrap("mapping(address=>mapping(address=>bool)) operatorApprovals; function a(address o) public { operatorApprovals[msg.sender][o] = true; }")),
    ("SG006", False, wrap("bool init; address owner; function initialize(address o) public { require(!init); init = true; owner = o; }")),
    ("SG007", True, wrap("mapping(address=>uint) b; function t(address to, uint a) public { b[msg.sender] -= a; b[to] += a; }", "pragma solidity ^0.4.24;")),
    ("SG007", True, wrap("mapping(address=>uint) b; function t(address to, uint a) public { require(b[msg.sender] - a >= 0); b[msg.sender] -= a; }", "pragma solidity ^0.6.0;")),
    ("SG007", False, wrap("mapping(address=>uint) b; function t(address to, uint a) public { b[msg.sender] -= a; b[to] += a; }")),
    ("SG007", False, wrap("using SafeMath for uint; mapping(address=>uint) b; function t(address to, uint a) public { b[to] = b[to].add(a); }", "pragma solidity ^0.4.24;")),
    ("SG007", False, wrap("mapping(address=>uint) b; function t(address to, uint a) public { require(b[msg.sender] >= a); require(b[to] + a >= b[to]); b[msg.sender] -= a; b[to] += a; }", "pragma solidity ^0.4.24;")),
    ("SG008", True, wrap("uint r; function p() public { r = uint(keccak256(abi.encodePacked(block.timestamp))) % 10; }")),
    ("SG008", True, wrap("function p(uint d) public view returns (bool) { return block.timestamp >= d; }")),
    ("SG008", False, wrap("uint last; function p() public { last = block.timestamp; }")),
    ("SG010", True, wrap("address[] u; mapping(address=>uint) r; function p() public { for (uint i = 0; i < u.length; i++) { r[u[i]] += 1; } }")),
    ("SG010", True, wrap("address payable[] u; function p() public { for (uint i = 0; i < u.length; i++) { u[i].transfer(1); } }")),
    ("SG010", False, wrap("function p(uint[] memory ids) public pure returns (uint t) { for (uint i = 0; i < ids.length; i++) { t += ids[i]; } }")),
    ("SG010", False, wrap("address[] u; uint[] r; function p(uint s, uint e) public { for (uint i = s; i < e && i < u.length; i++) { r.push(i); } }")),
    ("SG010", False, wrap("uint[10] s; function p() public { for (uint i = 0; i < 10; i++) { s[i] += 1; } }")),
]


@pytest.mark.parametrize("det,expected,src", CASES, ids=[f"{d}-{'pos' if e else 'neg'}-{i}" for i, (d, e, _) in enumerate(CASES)])
def test_detector_case(det, expected, src):
    got = ids(src)
    assert (det in got) == expected, f"{det} expected={expected} got={got}"


def test_pragma_findings():
    f = lambda s: [x for x in scan_source(s, "t.sol", use_ml=False) if x.id == "SG009"]
    assert f("pragma solidity ^0.8.20; contract A {}")[0].snippet == "pragma solidity 0.8.20;"
    assert f("pragma solidity 0.8.24; contract A {}") == []
    assert f("contract A {}")[0].title == "Missing pragma"


def test_severity_and_metadata():
    src = wrap("mapping(address=>uint) b; function w(uint a) public { (bool ok,) = msg.sender.call{value: a}(\"\"); require(ok); b[msg.sender] -= a; }")
    (f,) = [x for x in scan_source(src, "bank.sol", use_ml=False) if x.id == "SG001"]
    assert f.severity == "high" and f.file == "bank.sol" and f.line == 4
    assert f.contract == "T" and f.function == "w"
    assert f.description and f.fix and f.snippet


def test_reentrancy_snippet_moves_update_above_call():
    src = (
        "pragma solidity 0.8.20;\ncontract T {\n mapping(address=>uint) b;\n function w(uint a) public {\n"
        "  require(b[msg.sender] >= a);\n  (bool ok,) = msg.sender.call{value: a}(\"\");\n  require(ok);\n"
        "  b[msg.sender] -= a;\n }\n}"
    )
    (f,) = [x for x in scan_source(src, "t.sol", use_ml=False) if x.id == "SG001"]
    lines = [l.strip() for l in f.snippet.splitlines()]
    assert lines.index("b[msg.sender] -= a;") < next(i for i, l in enumerate(lines) if ".call{" in l)


def test_patched_code_drops_the_comment_about_the_old_order():
    f = next(f for f in scan_paths([SAMPLES / "vulnerable" / "EtherBank.sol"], use_ml=False).findings if f.id == "SG001")
    assert "balances[msg.sender] -= amount;" in f.snippet and "too late" not in f.snippet


def test_unchecked_call_snippet_adds_require():
    (f,) = [x for x in scan_source(wrap("function f(address a) public { a.call(\"\"); }"), "t.sol", use_ml=False) if x.id == "SG003"]
    assert "(bool success, ) = a.call" in f.snippet and "require(success" in f.snippet


# --------------------------------------------------------------- bundled samples
EXPECTED = {
    "EtherBank.sol": {"SG001", "SG009"},
    "LegacyBank.sol": {"SG001", "SG007", "SG009"},
    "TxOriginWallet.sol": {"SG002"},
    "UncheckedCalls.sol": {"SG003"},
    "DelegateProxy.sol": {"SG004"},
    "SelfDestructable.sol": {"SG005"},
    "UnprotectedAdmin.sol": {"SG006"},
    "OverflowToken.sol": {"SG007", "SG009"},
    "Lottery.sol": {"SG008"},
    "Payout.sol": {"SG010"},
}


@pytest.mark.parametrize("name,expected", EXPECTED.items())
def test_vulnerable_samples(name, expected):
    res = scan_paths([str(SAMPLES / "vulnerable" / name)], use_ml=False)
    assert {f.id for f in res.findings} == expected


def test_safe_samples_have_no_findings():
    res = scan_paths([str(SAMPLES / "safe")], use_ml=False)
    assert len(res.files) == 4
    assert res.findings == [], [(f.file, f.id, f.line) for f in res.findings]
