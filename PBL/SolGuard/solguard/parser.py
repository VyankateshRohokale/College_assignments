"""Lenient structural parser: pragmas, contracts, state variables, functions, modifiers.

It does not build an expression tree. Function bodies stay as token lists and the
analysis layer works on statements. Unknown constructs are skipped, never fatal.
"""
from __future__ import annotations

import re

from .lexer import strip_comments, tokenize
from .syntax import Contract, Function, Param, Pragma, SourceUnit, StateVar, Token

_PAIRS = {"(": ")", "[": "]", "{": "}"}
_VIS = {"public", "external", "internal", "private"}
_MUT = {"view", "pure", "payable", "constant"}
_STATE_MODS = {"public", "private", "internal", "constant", "immutable", "override", "transient"}
_LOCATIONS = {"memory", "storage", "calldata"}


def match_close(toks: list[Token], i: int) -> int:
    """Index of the bracket closing toks[i]; last token index if unterminated."""
    o = toks[i].text
    c = _PAIRS[o]
    depth = 0
    for j in range(i, len(toks)):
        t = toks[j].text
        if t == o:
            depth += 1
        elif t == c:
            depth -= 1
            if depth == 0:
                return j
    return len(toks) - 1


def match_open(toks: list[Token], i: int) -> int:
    """Index of the bracket opening toks[i] (a closing bracket); 0 if unterminated."""
    c = toks[i].text
    o = {v: k for k, v in _PAIRS.items()}[c]
    depth = 0
    for j in range(i, -1, -1):
        t = toks[j].text
        if t == c:
            depth += 1
        elif t == o:
            depth -= 1
            if depth == 0:
                return j
    return 0


def split_top(toks: list[Token], sep: str) -> list[list[Token]]:
    parts: list[list[Token]] = [[]]
    depth = 0
    for t in toks:
        if t.text in _PAIRS:
            depth += 1
        elif t.text in (")", "]", "}"):
            depth -= 1
        if t.text == sep and depth == 0:
            parts.append([])
        else:
            parts[-1].append(t)
    return parts


def _skip_statement(toks: list[Token], j: int) -> int:
    """Index just past the next top-level ';' starting at j."""
    depth = 0
    while j < len(toks):
        t = toks[j].text
        if t in _PAIRS:
            depth += 1
        elif t in (")", "]", "}"):
            depth -= 1
        elif t == ";" and depth <= 0:
            return j + 1
        j += 1
    return j


def _skip_block(toks: list[Token], j: int) -> int:
    """Index just past the next '{...}' block starting at j."""
    while j < len(toks) and toks[j].text != "{":
        j += 1
    if j >= len(toks):
        return j
    return match_close(toks, j) + 1


def _parse_params(toks: list[Token]) -> list[Param]:
    params = []
    for part in split_top(toks, ","):
        if not part:
            continue
        name = ""
        rest = part
        if len(part) >= 2 and part[-1].kind == "ident" and part[-1].text not in _LOCATIONS | {"payable"}:
            name = part[-1].text
            rest = part[:-1]
        type_text = "".join(t.text for t in rest if t.text not in _LOCATIONS)
        params.append(Param(type_text, name))
    return params


def _parse_function(toks: list[Token], j: int, kw: str, contract_name: str):
    n = len(toks)
    k = j + 1
    if kw == "function":
        if k < n and toks[k].text == "(":
            name = ""
        else:
            name = toks[k].text if k < n else ""
            k += 1
    else:
        name = kw
    if k >= n or toks[k].text != "(":
        return None, j + 1
    pc = match_close(toks, k)
    params = _parse_params(toks[k + 1 : pc])
    k = pc + 1
    vis = mut = None
    mods: list[str] = []
    while k < n and toks[k].text not in ("{", ";"):
        w = toks[k]
        if w.text in _VIS:
            vis = w.text
            k += 1
        elif w.text in _MUT:
            mut = w.text
            k += 1
        elif w.text == "virtual":
            k += 1
        elif w.text in ("override", "returns"):
            k += 1
            if k < n and toks[k].text == "(":
                k = match_close(toks, k) + 1
        elif w.kind == "ident":
            mods.append(w.text)
            k += 1
            if k < n and toks[k].text == "(":
                k = match_close(toks, k) + 1
        else:
            k += 1
    body = None
    end_line = toks[min(k, n - 1)].line
    if k < n and toks[k].text == "{":
        e = match_close(toks, k)
        body = toks[k + 1 : e]
        end_line = toks[e].line
        k = e + 1
    elif k < n:
        k += 1
    if kw == "function":
        if name == "":
            kind, name = "fallback", "fallback"
        elif name == contract_name:
            kind = "constructor"  # pre-0.5 constructor
        else:
            kind = "function"
    else:
        kind = kw
    fn = Function(name, kind, contract_name, params, vis, mut, mods, body, toks[j].line, end_line)
    return fn, k


def _parse_state_var(stmt: list[Token]):
    eq = next((k for k, t in enumerate(stmt) if t.text == "="), len(stmt))
    head = stmt[:eq]
    name_tok = next((t for t in reversed(head) if t.kind == "ident" and t.text not in _STATE_MODS), None)
    if name_tok is None:
        return None
    type_toks = [t for t in head if t is not name_tok and t.text not in _STATE_MODS]
    if not type_toks:
        return None
    words = {t.text for t in head}
    is_mapping = type_toks[0].text == "mapping"
    dyn = not is_mapping and any(
        type_toks[i].text == "[" and type_toks[i + 1].text == "]" for i in range(len(type_toks) - 1)
    )
    return StateVar(
        name=name_tok.text,
        type_text="".join(t.text for t in type_toks),
        line=name_tok.line,
        is_mapping=is_mapping,
        is_dynamic_array=dyn,
        constant="constant" in words,
        immutable="immutable" in words,
    )


def _parse_contract(toks: list[Token], i: int, unit: SourceUnit) -> int:
    n = len(toks)
    if toks[i].text == "abstract":
        i += 1
    kind = toks[i].text
    if i + 1 >= n:
        return n
    name = toks[i + 1].text
    k = i + 2
    bases: list[str] = []
    if k < n and toks[k].text == "is":
        k += 1
        while k < n and toks[k].text != "{":
            if toks[k].text == "(":
                k = match_close(toks, k) + 1
                continue
            if toks[k].kind == "ident" and (k + 1 >= n or toks[k + 1].text != "."):
                bases.append(toks[k].text)
            k += 1
    while k < n and toks[k].text != "{":
        k += 1
    if k >= n:
        return n
    close = match_close(toks, k)
    c = Contract(name=name, kind=kind, bases=bases, line=toks[i].line, end_line=toks[close].line)
    j = k + 1
    while j < close:
        t = toks[j].text
        if t == "function":
            fn, j2 = _parse_function(toks, j, "function", name)
            if fn:
                c.functions.append(fn)
            j = j2
        elif t in ("constructor", "fallback", "receive") and j + 1 < n and toks[j + 1].text == "(":
            fn, j = _parse_function(toks, j, t, name)
            if fn:
                c.functions.append(fn)
        elif t == "modifier":
            nm = toks[j + 1].text if j + 1 < n else ""
            k2 = j + 2
            # reuse the function parser by faking the keyword layout
            if k2 < n and toks[k2].text == "(":
                fn, j = _parse_function(toks, j, "function", name)
            else:  # modifier without parentheses
                k3 = k2
                while k3 < n and toks[k3].text not in ("{", ";"):
                    k3 += 1
                body = None
                end_line = toks[min(k3, n - 1)].line
                if k3 < n and toks[k3].text == "{":
                    e = match_close(toks, k3)
                    body, end_line = toks[k3 + 1 : e], toks[e].line
                    k3 = e + 1
                fn = Function(nm, "modifier", name, [], None, None, [], body, toks[j].line, end_line)
                j = k3
            if fn:
                fn.kind = "modifier"
                c.modifiers[fn.name] = fn
        elif t in ("event", "error", "using", "pragma", "import"):
            if t == "using" and any(x.text == "SafeMath" for x in toks[j : _skip_statement(toks, j)]):
                c.using_safemath = True
            j = _skip_statement(toks, j)
        elif t in ("struct", "enum"):
            j = _skip_block(toks, j)
        elif t == ";":
            j += 1
        else:
            end = _skip_statement(toks, j)
            sv = _parse_state_var([x for x in toks[j : end - 1]]) if end - 1 > j else None
            if sv and sv.name not in c.state_vars:
                c.state_vars[sv.name] = sv
            j = max(end, j + 1)
    unit.contracts.append(c)
    return close + 1


def parse(text: str, path: str = "<memory>") -> SourceUnit:
    clean = strip_comments(text)
    toks = tokenize(clean)
    unit = SourceUnit(path=path, text=text, lines=text.splitlines())
    for m in re.finditer(r"\bpragma\s+solidity\s+([^;]+);", clean):
        unit.pragmas.append(Pragma(m.group(1).strip(), clean.count("\n", 0, m.start()) + 1))
    unit.uses_safemath = bool(re.search(r"\bSafeMath\b", clean))
    i, n = 0, len(toks)
    while i < n:
        t = toks[i].text
        if t in ("contract", "interface", "library") or (
            t == "abstract" and i + 1 < n and toks[i + 1].text == "contract"
        ):
            i = _parse_contract(toks, i, unit)
        elif t in ("pragma", "import", "using", "type", "error", "event"):
            i = _skip_statement(toks, i)
        elif t in ("struct", "enum"):
            i = _skip_block(toks, i)
        elif t == "function":  # free function: skip its body
            j = i
            while j < n and toks[j].text not in ("{", ";"):
                j += 1
            i = match_close(toks, j) + 1 if j < n and toks[j].text == "{" else j + 1
        else:
            i += 1
    return unit
