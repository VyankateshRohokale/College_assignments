from solguard.analysis import split_statements, low_level_calls, state_writes, version_range, is_floating, overflow_mode
from solguard.lexer import strip_comments, tokenize
from solguard.parser import parse

SRC = """// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;
import "./Other.sol";

/* block
   comment with function fake() { } */
abstract contract Base { address public owner; }

contract Vault is Base {
    using SafeMath for uint256;
    mapping(address => uint256) public balances;
    address[] public users;
    uint256 public constant MAX = 10;
    address public immutable token;
    struct Item { uint a; uint b; }
    event Moved(address a);

    modifier onlyOwner() { require(msg.sender == owner); _; }
    constructor(address t) { token = t; }
    receive() external payable {}
    fallback() external payable { }
    function pay(address to, uint256 amt) external onlyOwner returns (bool ok) {
        (bool s, ) = to.call{value: amt}("");
        return s;
    }
    function peek() public view returns (uint256) { return balances[msg.sender]; }
}
"""


def test_comments_are_blanked_but_lines_survive():
    clean = strip_comments("a // x\nb /* y\nz */ c\n\"//keep\"")
    assert clean.count("\n") == 3
    assert "x" not in clean and "keep" in clean
    toks = tokenize(clean)
    assert [t.line for t in toks if t.text == "c"] == [3]


def test_parse_structure():
    unit = parse(SRC, "v.sol")
    assert unit.pragmas[0].version == "^0.8.20" and unit.pragmas[0].line == 2
    assert unit.uses_safemath
    assert [c.name for c in unit.contracts] == ["Base", "Vault"]
    v = unit.contract("Vault")
    assert v.bases == ["Base"] and v.using_safemath
    assert set(v.state_vars) == {"balances", "users", "MAX", "token"}
    assert v.state_vars["balances"].is_mapping
    assert v.state_vars["users"].is_dynamic_array
    assert v.state_vars["MAX"].constant and v.state_vars["token"].immutable
    kinds = {(f.name, f.kind) for f in v.functions}
    assert kinds == {("constructor", "constructor"), ("receive", "receive"), ("fallback", "fallback"), ("pay", "function"), ("peek", "function")}
    pay = next(f for f in v.functions if f.name == "pay")
    assert pay.visibility == "external" and pay.modifiers == ["onlyOwner"]
    assert [p.name for p in pay.params] == ["to", "amt"]
    assert "onlyOwner" in v.modifiers
    peek = next(f for f in v.functions if f.name == "peek")
    assert peek.mutability == "view" and peek.line == 26


def test_legacy_constructor_and_fallback():
    unit = parse("contract A { function A() public {} function() payable {} }")
    kinds = sorted(f.kind for f in unit.contracts[0].functions)
    assert kinds == ["constructor", "fallback"]


def test_parser_never_raises_on_garbage():
    for junk in ["", "contract {", "function (", "contract A { function f( }", "}}}{{{", "pragma"]:
        parse(junk)


def test_statement_split_keeps_call_options_together():
    unit = parse("contract A { function f(address a) public { (bool ok,) = a.call{value: 1}(\"\"); require(ok); if (ok) { x = 1; } } }")
    body = unit.contracts[0].functions[0].body
    stmts = split_statements(body)
    heads = [s.head for s in stmts]
    assert heads == ["(", "require", "if", "x"]
    calls = low_level_calls(stmts[0].tokens)
    assert len(calls) == 1 and calls[0].kind == "call" and calls[0].has_value


def test_token_transfer_is_not_an_ether_transfer():
    unit = parse("contract A { function f(address a) public { token.transfer(a, 5); a.transfer(5); } }")
    stmts = split_statements(unit.contracts[0].functions[0].body)
    assert low_level_calls(stmts[0].tokens) == []
    assert [c.kind for c in low_level_calls(stmts[1].tokens)] == ["transfer"]


def test_state_writes():
    unit = parse("contract A { uint x; uint[] arr; mapping(address=>uint) m; function f() public { x += 1; arr.push(2); m[msg.sender] = 3; uint y = x; delete m[msg.sender]; if (x == 2) {} } }")
    names = {"x", "arr", "m"}
    found = [state_writes(s.tokens, names) for s in split_statements(unit.contracts[0].functions[0].body)]
    assert [bool(w) for w in found] == [True, True, True, False, True, False]


def test_version_ranges():
    assert version_range("^0.8.20") == ((0, 8, 20), (0, 9, 0))
    assert version_range("^0.4.24") == ((0, 4, 24), (0, 5, 0))
    assert version_range("0.8.24") == ((0, 8, 24), (0, 8, 25))
    assert version_range(">=0.4.22 <0.9.0") == ((0, 4, 22), (0, 9, 0))
    assert version_range(">=0.6.0") == ((0, 6, 0), None)
    assert is_floating("^0.8.0") and is_floating(">=0.4.22 <0.9.0") and not is_floating("0.8.24")


def test_overflow_mode():
    assert overflow_mode(parse("pragma solidity ^0.4.24; contract A {}")) == "definite"
    assert overflow_mode(parse("pragma solidity >=0.4.22 <0.9.0; contract A {}")) == "possible"
    assert overflow_mode(parse("pragma solidity ^0.8.0; contract A {}")) is None
    assert overflow_mode(parse("contract A {}")) is None
