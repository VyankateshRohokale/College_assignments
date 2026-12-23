"""Facts about a function, shared by the detectors and by the ML feature extractor.

Everything here is a heuristic over tokens/statements. Each fact method answers one
question ("does this function write state after a low-level call?") and returns plain
data; detectors turn facts into findings and features.py turns them into numbers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from typing import Optional

from .parser import match_close, match_open, split_top
from .syntax import Contract, Function, SourceUnit, StateVar, Token

ELEM_RE = re.compile(r"^(u?int\d*|bool|address|bytes\d*|string|byte)$")
LOCATIONS = {"memory", "storage", "calldata"}
ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "|=", "&=", "^=", "<<=", ">>="}
ARITH_OPS = {"+", "-", "*", "**", "+=", "-=", "*=", "++", "--"}
LOWLEVEL = {"call", "delegatecall", "staticcall", "callcode", "send", "transfer"}
KEYWORDS = {"return", "delete", "emit", "require", "assert", "revert", "if", "for", "while", "else", "do"}

AUTH_NAME_RE = re.compile(
    r"(?i)(owner|admin|auth|role|governance|governor|operator|guardian|minter|manager|keeper|"
    r"whitelist|allowlist|controller|trusted|signer|approved)"
)
AUTH_CALL_RE = re.compile(
    r"(?i)^(_?check(owner|role|auth)\w*|_?only\w*|hasrole|isowner|_?require(owner|auth)\w*|isauthori[sz]ed|_?authori[sz]e\w*)$"
)
AUTH_MODIFIER_RE = re.compile(r"(?i)^(only\w*|auth\w*|requiresauth|restricted|ownable|isowner|whenowner)$")
REENTRANCY_RE = re.compile(r"(?i)(nonreentrant|noreentr|reentrancyguard|^lock$|^mutex$|^locked$)")
LOCK_VAR_RE = re.compile(r"(?i)(lock|mutex|entered|guard|^_?status$)")
PRIV_VAR_RE = re.compile(
    r"(?i)(owner|admin|governor|governance|controller|authority|operator|minter|guardian|implementation|paused|role)"
)
PRIV_EXCLUDE_RE = re.compile(r"(?i)(balance|count|total|amount|supply|fee|pending)")
STRONG_PRIV_RE = re.compile(r"(?i)(owner|admin|governor|governance|controller|authority|implementation)")


# --------------------------------------------------------------------------- statements


@dataclass
class Statement:
    tokens: list[Token]

    @property
    def line(self) -> int:
        return self.tokens[0].line

    @property
    def end_line(self) -> int:
        return self.tokens[-1].line

    @property
    def texts(self) -> list[str]:
        return [t.text for t in self.tokens]

    @property
    def head(self) -> str:
        return self.tokens[0].text


def _option_braces(body: list[Token]) -> set[int]:
    skip: set[int] = set()
    for i, t in enumerate(body):
        if t.text == "{" and i >= 2 and body[i - 1].kind == "ident" and body[i - 2].text in (".", "new"):
            skip.add(i)
            skip.add(match_close(body, i))
    return skip


def split_statements(body: list[Token]) -> list[Statement]:
    skip = _option_braces(body)
    stmts: list[Statement] = []
    cur: list[Token] = []
    depth = 0
    for i, t in enumerate(body):
        x = t.text
        if x in ("(", "["):
            depth += 1
        elif x in (")", "]"):
            depth -= 1
        if depth <= 0 and x in (";", "{", "}") and i not in skip:
            if cur:
                stmts.append(Statement(cur))
                cur = []
            continue
        cur.append(t)
    if cur:
        stmts.append(Statement(cur))
    return stmts


def declared_locals(toks: list[Token]) -> list[str]:
    """Names introduced by a declaration statement, in order."""
    if not toks:
        return []
    if toks[0].text == "for" and len(toks) > 2 and toks[1].text == "(":
        seg = []
        for t in toks[2:]:
            if t.text == ";":
                break
            seg.append(t)
        return declared_locals(seg)
    if toks[0].text == "(":
        close = match_close(toks, 0)
        names = []
        if close + 1 < len(toks) and toks[close + 1].text == "=":
            for part in split_top(toks[1:close], ","):
                if len(part) >= 2 and part[-1].kind == "ident" and part[-1].text not in LOCATIONS:
                    names.append(part[-1].text)
        return names
    eq = next((k for k, t in enumerate(toks) if t.text == "="), len(toks))
    head = toks[:eq]
    if len(head) >= 2 and head[-1].kind == "ident":
        first = head[0].text
        if (
            ELEM_RE.match(first)
            or any(h.text in LOCATIONS for h in head)
            or (len(head) == 2 and head[0].kind == "ident" and first not in KEYWORDS)
        ):
            return [head[-1].text]
    return []


@dataclass
class LowCall:
    kind: str
    idx: int  # index of the '.' in the statement tokens
    has_value: bool
    nargs: int
    end: int  # index of the closing ')'


def low_level_calls(toks: list[Token]) -> list[LowCall]:
    out = []
    n = len(toks)
    for i, t in enumerate(toks):
        if t.text != "." or i + 1 >= n or toks[i + 1].text not in LOWLEVEL:
            continue
        name = toks[i + 1].text
        k = i + 2
        has_value = False
        # legacy: .call.value(x).gas(y)(...)
        while k + 2 < n and toks[k].text == "." and toks[k + 1].text in ("value", "gas") and toks[k + 2].text == "(":
            if toks[k + 1].text == "value":
                has_value = True
            k = match_close(toks, k + 2) + 1
        if k < n and toks[k].text == "{":
            e = match_close(toks, k)
            if any(x.text == "value" for x in toks[k:e]):
                has_value = True
            k = e + 1
        if k >= n or toks[k].text != "(":
            continue
        e = match_close(toks, k)
        inner = toks[k + 1 : e]
        nargs = len([p for p in split_top(inner, ",") if p]) if inner else 0
        if name == "transfer" and nargs != 1:
            continue  # ERC-20 style token.transfer(to, amount), not an ether transfer
        out.append(LowCall(name, i, has_value, nargs, e))
    return out


def state_writes(toks: list[Token], names: set[str]) -> list[tuple[int, str]]:
    out = []
    n = len(toks)
    for i, t in enumerate(toks):
        if t.kind != "ident" or t.text not in names:
            continue
        if i > 0 and toks[i - 1].text == ".":
            continue
        j = i + 1
        pushpop = False
        while j < n:
            if toks[j].text == "[":
                j = match_close(toks, j) + 1
            elif toks[j].text == "." and j + 1 < n and toks[j + 1].kind == "ident":
                if toks[j + 1].text in ("push", "pop") and j + 2 < n and toks[j + 2].text == "(":
                    pushpop = True
                    break
                j += 2
            else:
                break
        nxt = toks[j].text if j < n else ""
        prev = toks[i - 1].text if i > 0 else ""
        if pushpop or nxt in ASSIGN_OPS or nxt in ("++", "--") or prev in ("++", "--", "delete"):
            out.append((i, t.text))
    return out


def receiver_tokens(toks: list[Token], dot_idx: int) -> list[Token]:
    j = dot_idx - 1
    while j >= 0:
        t = toks[j]
        if t.text in (")", "]"):
            j = match_open(toks, j) - 1
            continue
        if t.kind in ("ident", "num"):
            j -= 1
            if j >= 0 and toks[j].text == ".":
                j -= 1
                continue
        break
    return toks[j + 1 : dot_idx]


# --------------------------------------------------------------------------- versions


def _ver(m: re.Match) -> tuple[int, int, int]:
    return int(m.group(2)), int(m.group(3) or 0), int(m.group(4) or 0)


_COMPARATOR = re.compile(r"(\^|~|>=|<=|>|<|=)?\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")


def version_range(text: str) -> tuple[tuple[int, int, int], Optional[tuple[int, int, int]]]:
    """Approximate [lo, hi) of compilers a pragma admits. hi None = unbounded."""
    lo_all: Optional[tuple] = None
    hi_all: Optional[tuple] = None
    unbounded = False
    for alt in text.split("||"):
        lo: tuple = (0, 0, 0)
        hi: Optional[tuple] = None
        for m in _COMPARATOR.finditer(alt):
            op, v = m.group(1) or "=", _ver(m)
            a, b, c = v
            if op == "^":
                lo = max(lo, v)
                h = (a + 1, 0, 0) if a > 0 else (0, b + 1, 0) if b > 0 else (0, 0, c + 1)
                hi = h if hi is None else min(hi, h)
            elif op == "~":
                lo = max(lo, v)
                h = (a, b + 1, 0)
                hi = h if hi is None else min(hi, h)
            elif op in (">=", ">"):
                lo = max(lo, v if op == ">=" else (a, b, c + 1))
            elif op in ("<", "<="):
                h = v if op == "<" else (a, b, c + 1)
                hi = h if hi is None else min(hi, h)
            else:
                lo = max(lo, v)
                h = (a, b, c + 1)
                hi = h if hi is None else min(hi, h)
        lo_all = lo if lo_all is None else min(lo_all, lo)
        if hi is None:
            unbounded = True
        else:
            hi_all = hi if hi_all is None else max(hi_all, hi)
    return lo_all or (0, 0, 0), None if unbounded else hi_all


def is_floating(text: str) -> bool:
    return bool(re.search(r"[\^~<>]|\|\|", text))


def overflow_mode(unit: SourceUnit) -> Optional[str]:
    """'definite' if every admitted compiler is <0.8, 'possible' if some are, else None."""
    if not unit.pragmas:
        return None
    lo, hi = version_range(unit.pragmas[0].version)
    if hi is not None and hi <= (0, 8, 0):
        return "definite"
    if lo < (0, 8, 0):
        return "possible"
    return None


# --------------------------------------------------------------------------- authority


def _is_authority_check(toks: list[Token], state_vars: dict[str, StateVar]) -> bool:
    txt = [t.text for t in toks]
    for i, t in enumerate(toks):
        if t.kind == "ident" and AUTH_CALL_RE.match(t.text) and i + 1 < len(toks) and toks[i + 1].text == "(":
            return True
    if not txt or txt[0] not in ("require", "assert", "if"):
        return False
    sender_at = [
        i for i in range(len(txt) - 2) if txt[i] == "msg" and txt[i + 1] == "." and txt[i + 2] == "sender"
    ]
    if not sender_at:
        return False
    # X[msg.sender] with an authority-looking mapping
    for i in sender_at:
        if i >= 2 and txt[i - 1] == "[" and toks[i - 2].kind == "ident":
            sv = state_vars.get(toks[i - 2].text)
            if sv and sv.is_mapping and AUTH_NAME_RE.search(sv.name):
                return True
    # msg.sender ==/!= <address-typed state variable or owner()-like call>
    if "==" in txt or "!=" in txt:
        for t in toks:
            sv = state_vars.get(t.text) if t.kind == "ident" else None
            if sv and not sv.is_mapping and not sv.is_dynamic_array:
                first = sv.type_text
                if first.startswith("address") or not ELEM_RE.match(re.split(r"\W", first)[0]):
                    return True
        for i, t in enumerate(toks[:-1]):
            if t.kind == "ident" and AUTH_NAME_RE.search(t.text) and toks[i + 1].text == "(":
                return True
    return False


# --------------------------------------------------------------------------- facts


@dataclass
class ReentrancyFact:
    call_stmt: Statement
    writes: list[tuple[Statement, str]]


@dataclass
class CallFact:
    stmt: Statement
    call: LowCall
    reason: str


@dataclass
class PrivFact:
    stmt: Optional[Statement]
    reason: str
    severity: str


@dataclass
class LoopFact:
    line: int
    array: str
    external_call: bool


@dataclass
class TimestampFact:
    stmt: Statement
    severity: str
    reason: str


def _bases(unit: SourceUnit, contract: Contract, seen: Optional[set] = None) -> list[Contract]:
    seen = seen or {contract.name}
    out = []
    for b in contract.bases:
        c = unit.contract(b)
        if c and c.name not in seen:
            seen.add(c.name)
            out.append(c)
            out.extend(_bases(unit, c, seen))
    return out


class FunctionContext:
    def __init__(self, unit: SourceUnit, contract: Contract, fn: Function):
        self.unit, self.contract, self.fn = unit, contract, fn

    # ---- structure
    @cached_property
    def stmts(self) -> list[Statement]:
        return split_statements(self.fn.body or [])

    @cached_property
    def family(self) -> list[Contract]:
        return [self.contract] + _bases(self.unit, self.contract)

    @cached_property
    def state_vars(self) -> dict[str, StateVar]:
        merged: dict[str, StateVar] = {}
        for c in reversed(self.family):
            merged.update(c.state_vars)
        return merged

    @cached_property
    def modifier_defs(self) -> dict[str, Function]:
        merged: dict[str, Function] = {}
        for c in reversed(self.family):
            merged.update(c.modifiers)
        return merged

    @cached_property
    def locals(self) -> set[str]:
        names = {p.name for p in self.fn.params if p.name}
        for s in self.stmts:
            names.update(declared_locals(s.tokens))
        return names

    @cached_property
    def writable_state(self) -> set[str]:
        return {n for n, v in self.state_vars.items() if not (v.constant or v.immutable)} - self.locals

    @property
    def is_public(self) -> bool:
        if self.fn.kind == "constructor" or self.contract.kind == "interface":
            return False
        return self.fn.visibility in ("public", "external", None)

    @property
    def is_readonly(self) -> bool:
        return self.fn.mutability in ("view", "pure", "constant")

    def siblings(self) -> list["FunctionContext"]:
        out = []
        for c in self.family:
            for f in c.functions:
                if f is not self.fn and f.body is not None:
                    out.append(FunctionContext(self.unit, c, f))
        return out

    # ---- guards
    @cached_property
    def has_access_control(self) -> bool:
        for m in self.fn.modifiers:
            d = self.modifier_defs.get(m)
            if d is not None and d.body is not None:
                if any(_is_authority_check(s.tokens, self.state_vars) for s in split_statements(d.body)):
                    return True
            elif AUTH_MODIFIER_RE.match(m):
                return True
        return any(_is_authority_check(s.tokens, self.state_vars) for s in self.stmts)

    @cached_property
    def has_reentrancy_guard(self) -> bool:
        for m in self.fn.modifiers:
            if REENTRANCY_RE.search(m):
                return True
            d = self.modifier_defs.get(m)
            if d is not None and d.body is not None:
                names = {n for n in self.state_vars if LOCK_VAR_RE.search(n)}
                if names and any(state_writes(s.tokens, names) for s in split_statements(d.body)):
                    return True
        return False

    @cached_property
    def has_initializer_guard(self) -> bool:
        if not self.fn.name.lower().startswith(("init", "reinit")):
            return False
        if any(m.lower().startswith(("initializer", "reinitializer", "onlyinit")) for m in self.fn.modifiers):
            return True
        return any(
            s.head in ("require", "if") and any(t.kind == "ident" and re.search(r"(?i)init", t.text) for t in s.tokens)
            for s in self.stmts
        )

    # ---- facts
    @cached_property
    def reentrancy(self) -> Optional[ReentrancyFact]:
        if self.is_readonly or self.has_reentrancy_guard or self.fn.kind == "constructor":
            return None
        names = self.writable_state
        first: Optional[Statement] = None
        later: list[tuple[Statement, str]] = []
        lock_set = False
        for s in self.stmts:
            writes = state_writes(s.tokens, names)
            if first is None:
                if any(LOCK_VAR_RE.search(nm) for _, nm in writes):
                    lock_set = True
                if any(c.kind == "call" for c in low_level_calls(s.tokens)):
                    first = s
            else:
                later.extend((s, nm) for _, nm in writes)
        if first and later and not lock_set:
            return ReentrancyFact(first, later)
        return None

    @cached_property
    def tx_origin_uses(self) -> list[tuple[Statement, bool]]:
        """(statement, used_for_authorization)."""
        out = []
        for s in self.stmts:
            t = s.texts
            if not any(t[i : i + 3] == ["tx", ".", "origin"] for i in range(len(t) - 2)):
                continue
            has_sender = any(t[i : i + 3] == ["msg", ".", "sender"] for i in range(len(t) - 2))
            compared = "==" in t or "!=" in t
            if has_sender and compared:
                continue  # tx.origin == msg.sender: the "no contracts" check, not an auth bypass
            out.append((s, compared and s.head in ("require", "if", "assert")))
        return out

    @cached_property
    def unchecked_calls(self) -> list[CallFact]:
        out = []
        for si, s in enumerate(self.stmts):
            calls = [c for c in low_level_calls(s.tokens) if c.kind != "transfer"]
            if not calls or s.head in ("require", "assert", "if", "while", "return", "emit"):
                continue
            declared = declared_locals(s.tokens)
            if declared:
                flag = declared[0]
                used = any(t.text == flag for later in self.stmts[si + 1 :] for t in later.tokens)
                if used:
                    continue
                reason = f"the success flag '{flag}' is never checked"
            elif any(t.text == "=" for t in s.tokens):
                continue
            else:
                reason = "the return value is ignored"
            out.append(CallFact(s, calls[0], reason))
        return out

    @cached_property
    def delegatecalls(self) -> list[CallFact]:
        out = []
        for s in self.stmts:
            for c in low_level_calls(s.tokens):
                if c.kind not in ("delegatecall", "callcode"):
                    continue
                recv = receiver_tokens(s.tokens, c.idx)
                idents = {t.text for t in recv if t.kind == "ident"}
                joined = "".join(t.text for t in recv)
                reason = None
                if "msg.sender" in joined:
                    reason = "the target is the caller's own address"
                elif self.is_public and idents & {p.name for p in self.fn.params if p.name}:
                    reason = "the target address is a function parameter supplied by the caller"
                else:
                    for name in sorted(idents & self.writable_state):
                        for sib in self.siblings():
                            if (
                                sib.is_public
                                and not sib.has_access_control
                                and not sib.has_initializer_guard
                                and any(nm == name for st in sib.stmts for _, nm in state_writes(st.tokens, {name}))
                            ):
                                reason = f"'{name}' can be changed by anyone through {sib.fn.name}()"
                                break
                        if reason:
                            break
                if reason:
                    out.append(CallFact(s, c, reason))
        return out

    @cached_property
    def selfdestructs(self) -> list[Statement]:
        if not self.is_public:
            return []
        out = []
        for s in self.stmts:
            t = s.texts
            if any(x in ("selfdestruct", "suicide") and i + 1 < len(t) and t[i + 1] == "(" for i, x in enumerate(t)):
                out.append(s)
        return out

    @cached_property
    def privileged_ops(self) -> list[PrivFact]:
        if (
            not self.is_public
            or self.is_readonly
            or self.has_initializer_guard
            or self.fn.kind in ("constructor", "modifier")
        ):
            return []
        out: list[PrivFact] = []
        for s in self.stmts:
            t = s.tokens
            for idx, name in state_writes(t, self.writable_state):
                if not PRIV_VAR_RE.search(name) or PRIV_EXCLUDE_RE.search(name):
                    continue
                # user-scoped write such as operatorApprovals[msg.sender] = ...
                tail = "".join(x.text for x in t[idx + 1 : idx + 6])
                if tail.startswith("[msg.sender]"):
                    continue
                sev = "high" if STRONG_PRIV_RE.search(name) else "medium"
                out.append(PrivFact(s, f"it changes the privileged variable '{name}'", sev))
                break
            txt = "".join(x.text for x in t)
            if ("address(this).balance" in txt or "this.balance" in txt) and any(
                c.kind in ("send", "transfer") or (c.kind == "call" and c.has_value) for c in low_level_calls(t)
            ):
                out.append(PrivFact(s, "it sends out the whole contract balance", "high"))
        if (
            self.fn.name.lower().startswith("mint")
            and self.fn.mutability != "payable"
            and not any(x.text == "value" for s in self.stmts for x in s.tokens)
            and any(state_writes(s.tokens, self.writable_state) for s in self.stmts)
        ):
            out.append(PrivFact(self.stmts[0] if self.stmts else None, "it creates new tokens for any caller", "medium"))
        return out

    @cached_property
    def arithmetic(self) -> list[Statement]:
        mode = overflow_mode(self.unit)
        if (
            not mode
            or self.unit.uses_safemath
            or self.contract.using_safemath
            or self.is_readonly
            or self.fn.kind in ("constructor", "modifier")
        ):
            return []
        out = []
        guarded: set[str] = set()  # state variables an earlier require/assert/if already range-checks
        for s in self.stmts:
            comparisons = [i for i, t in enumerate(s.tokens) if t.text in ("<", ">", "<=", ">=")]
            # `x - y >= 0` is always true for unsigned numbers, so it protects nothing
            real = [i for i in comparisons if [t.text for t in s.tokens[i : i + 2]] != [">=", "0"]]
            if s.head in ("require", "assert", "if") and real:
                guarded |= {t.text for t in s.tokens if t.kind == "ident" and t.text in self.state_vars}
            if s.head in ("for", "require", "assert", "emit", "revert"):
                continue
            if any(t.text in ARITH_OPS for t in s.tokens):
                written = {nm for _, nm in state_writes(s.tokens, self.writable_state)}
                if written and written <= guarded:
                    continue
                out.append(s)
        return out

    @cached_property
    def timestamp_uses(self) -> list[TimestampFact]:
        out = []
        for s in self.stmts:
            t = s.texts
            uses = any(t[i : i + 3] == ["block", ".", "timestamp"] for i in range(len(t) - 2)) or any(
                x == "now" and (i == 0 or t[i - 1] != ".") and "now" not in self.locals for i, x in enumerate(t)
            )
            if not uses:
                continue
            if "%" in t or any(x in ("keccak256", "sha3", "sha256", "blockhash") for x in t):
                out.append(TimestampFact(s, "medium", "used as a source of randomness"))
            elif "==" in t or "!=" in t:
                out.append(TimestampFact(s, "medium", "compared for exact equality"))
            elif any(x in ("<", ">", "<=", ">=") for x in t):
                out.append(TimestampFact(s, "low", "used in a time comparison"))
        return out

    @cached_property
    def loops(self) -> list[LoopFact]:
        body = self.fn.body or []
        out = []
        dyn = {n for n, v in self.state_vars.items() if v.is_dynamic_array} - self.locals
        counters = {
            n
            for n, v in self.state_vars.items()
            if not v.is_mapping and re.match(r"u?int", v.type_text) and re.search(r"(?i)(count|length|size|total|num)", n)
        } - self.locals - {n for n, v in self.state_vars.items() if v.constant or v.immutable}
        for i, t in enumerate(body):
            if t.text not in ("for", "while") or i + 1 >= len(body) or body[i + 1].text != "(":
                continue
            if i > 0 and body[i - 1].text == ".":
                continue
            hc = match_close(body, i + 1)
            header = body[i + 2 : hc]
            if t.text == "for":
                parts = split_top(header, ";")
                cond = parts[1] if len(parts) >= 2 else []
            else:
                cond = header
            conjuncts = split_top(cond, "&&")
            bound = None
            for part in conjuncts:
                txt = [x.text for x in part]
                for k in range(len(txt) - 2):
                    if txt[k + 1] == "." and txt[k + 2] == "length" and txt[k] in dyn:
                        bound = txt[k]
                if bound is None:
                    for x in part:
                        if x.text in counters:
                            bound = x.text
            if bound is None:
                continue
            # bounded when another conjunct caps the loop independently of the state size
            if any(
                not any(x.text == bound or x.text == "length" for x in part) and any(x.text in ("<", "<=") for x in part)
                for part in conjuncts
            ):
                continue
            after = hc + 1
            if after < len(body) and body[after].text == "{":
                end = match_close(body, after)
            else:
                end = after
                while end < len(body) and body[end].text != ";":
                    end += 1
            loop_body = body[after : end + 1]
            ext = any(c.kind in ("call", "send", "transfer") for c in low_level_calls(loop_body))
            out.append(LoopFact(t.line, bound, ext))
        return out


def iter_contexts(unit: SourceUnit):
    for c in unit.contracts:
        if c.kind == "interface":
            continue
        for f in c.functions:
            if f.body is not None and f.kind != "constructor":
                yield FunctionContext(unit, c, f)
