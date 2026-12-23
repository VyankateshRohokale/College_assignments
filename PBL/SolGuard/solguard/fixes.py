"""Build 'suggested fix' snippets from the user's own source lines where possible."""
from __future__ import annotations

import re

from .analysis import Statement, version_range
from .syntax import Function, SourceUnit


def _indent(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


_NO_SPACE_BEFORE = {")", "]", ",", ";", ".", "(", "[", ":", "++", "--"}
_NO_SPACE_AFTER = {"(", "[", ".", "!", "~"}


def tokens_text(toks) -> str:
    """Readable source text rebuilt from tokens (used when a statement shares its line with other code)."""
    out = ""
    prev = None
    for t in toks:
        x = t.text
        if prev is None:
            out = x
        elif x == "{" and (prev.kind == "ident" or prev.text in (")", ".")):
            out += x
        elif x in _NO_SPACE_BEFORE or prev.text in _NO_SPACE_AFTER:
            out += x
        else:
            out += " " + x
        prev = t
    return out


def _stmt_text(unit: SourceUnit, st: Statement) -> str:
    return tokens_text(st.tokens).rstrip(";") + ";"


def _stmt_indent(unit: SourceUnit, st: Statement) -> str:
    line = unit.line_text(st.line)
    return _indent(line) if line.strip().startswith(st.tokens[0].text) else "    "


def reorder_effects_first(unit: SourceUnit, fn: Function, call: Statement, write: Statement) -> str:
    """Function source with the state-update line moved above the external call line."""
    w0, w1, c0 = write.line, write.end_line, call.line
    wl = unit.span(w0, w1)
    if w0 <= c0 or any("{" in l or "}" in l for l in wl):
        return ""
    lines = unit.span(fn.line, fn.end_line)
    off = fn.line
    # a comment on the moved line described the old order, so rebuild a one-line statement without it
    moved = [_stmt_text(unit, write)] if w0 == w1 and "//" in wl[0] else wl
    keep = [(off + i, l) for i, l in enumerate(lines) if not (w0 <= off + i <= w1)]
    out: list[str] = []
    ind = _indent(unit.line_text(c0))
    for n, l in keep:
        if n == c0:
            out.extend(ind + m.strip() for m in moved)
        out.append(l)
    return "\n".join(out)


def checks_effects_interactions(unit: SourceUnit, fn: Function, call: Statement, write_stmt: Statement) -> str:
    patched = reorder_effects_first(unit, fn, call, write_stmt)
    if patched:
        return patched
    ind = "    "
    return "\n".join(
        [
            "// 1. checks   2. effects (update state)   3. interactions (external call)",
            ind + _stmt_text(unit, write_stmt),
            ind + _stmt_text(unit, call),
            ind + 'require(success, "call failed");',
        ]
    )


def checked_call(unit: SourceUnit, st: Statement, kind: str, reason: str) -> str:
    raw = _stmt_text(unit, st).rstrip(";")
    ind = _stmt_indent(unit, st)
    if "never checked" in reason:
        return f'{ind}{raw};\n{ind}require(success, "low-level call failed");'
    if kind == "send":
        return f'{ind}bool success = {raw};\n{ind}require(success, "send failed");'
    return f'{ind}(bool success, ) = {raw};\n{ind}require(success, "low-level call failed");'


def tx_origin_fix(unit: SourceUnit, st: Statement) -> str:
    return "\n".join(l.replace("tx.origin", "msg.sender") for l in unit.span(st.line, st.end_line))


def access_control_fix(unit: SourceUnit, fn: Function, owner_hint: str = "owner") -> str:
    header = unit.line_text(fn.line)
    patched = header
    if "{" in header and "onlyOwner" not in header:
        patched = re.sub(r"\s*\{", " onlyOwner {", header, count=1)
    return "\n".join(
        [
            "// declare once in the contract",
            f"modifier onlyOwner() {{ require(msg.sender == {owner_hint}, \"not owner\"); _; }}",
            "",
            "// then restrict the function",
            patched.strip(),
        ]
    )


def delegatecall_fix(target: str) -> str:
    return "\n".join(
        [
            "// the logic contract is fixed at deployment and cannot be changed by callers",
            "address private immutable LOGIC;",
            "constructor(address logic) { LOGIC = logic; }",
            "",
            "(bool success, ) = LOGIC.delegatecall(data);",
            'require(success, "delegatecall failed");',
        ]
    )


def pin_pragma(version_text: str) -> str:
    lo, _ = version_range(version_text)
    return f"pragma solidity {lo[0]}.{lo[1]}.{lo[2]};"


LOOP_FIX = """// let callers process a bounded slice instead of the whole array
uint256 public nextIndex;
function processBatch(uint256 maxItems) external {
    uint256 end = nextIndex + maxItems;
    if (end > items.length) end = items.length;
    for (uint256 i = nextIndex; i < end; i++) { /* work on items[i] */ }
    nextIndex = end;
}
// for payouts, let each user pull their own funds (withdraw pattern) instead of looping over transfers"""
