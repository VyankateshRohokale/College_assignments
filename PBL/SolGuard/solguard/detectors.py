"""Detectors: turn analysis facts into findings with explanations and fixes."""
from __future__ import annotations

from typing import Callable

from . import fixes
from .analysis import FunctionContext, is_floating
from .findings import Finding
from .syntax import SourceUnit


def _f(ctx: FunctionContext, id_: str, title: str, sev: str, line: int, desc: str, fix: str, snippet: str = "") -> Finding:
    return Finding(
        id=id_,
        title=title,
        severity=sev,
        file=ctx.unit.path,
        line=line,
        contract=ctx.contract.name,
        function=ctx.fn.name,
        description=desc,
        fix=fix,
        snippet=snippet,
    )


def reentrancy(ctx: FunctionContext) -> list[Finding]:
    r = ctx.reentrancy
    if not r:
        return []
    names = sorted({n for _, n in r.writes})
    write_stmt = r.writes[0][0]
    return [
        _f(
            ctx,
            "SG001",
            "Reentrancy",
            "high",
            r.call_stmt.line,
            f"{ctx.fn.name}() makes a low-level call (line {r.call_stmt.line}) and only afterwards updates "
            f"{', '.join(names)} (line {write_stmt.line}). The receiver can call back into the contract "
            "before the update happens and repeat the action, for example withdrawing the same balance many times.",
            "Follow checks-effects-interactions: update the state first, make the external call last. "
            "Also consider a nonReentrant guard.",
            fixes.checks_effects_interactions(ctx.unit, ctx.fn, r.call_stmt, write_stmt),
        )
    ]


def tx_origin(ctx: FunctionContext) -> list[Finding]:
    out = []
    for st, auth in ctx.tx_origin_uses:
        out.append(
            _f(
                ctx,
                "SG002",
                "tx.origin used for authorization" if auth else "tx.origin used",
                "high" if auth else "medium",
                st.line,
                "tx.origin is the externally owned account that started the whole transaction, not the "
                "direct caller. A malicious contract can trick the owner into calling it and then act with "
                "the owner's tx.origin, passing this check.",
                "Use msg.sender for authorization.",
                fixes.tx_origin_fix(ctx.unit, st),
            )
        )
    return out


def unchecked_call(ctx: FunctionContext) -> list[Finding]:
    out = []
    for cf in ctx.unchecked_calls:
        out.append(
            _f(
                ctx,
                "SG003",
                "Unchecked low-level call",
                "medium",
                cf.stmt.line,
                f".{cf.call.kind}() does not revert on failure and {cf.reason}. If the call fails the "
                "function carries on as if it had worked, so balances can be debited without the transfer happening.",
                "Capture the success flag and revert when it is false.",
                fixes.checked_call(ctx.unit, cf.stmt, cf.call.kind, cf.reason),
            )
        )
    return out


def delegatecall(ctx: FunctionContext) -> list[Finding]:
    out = []
    for cf in ctx.delegatecalls:
        out.append(
            _f(
                ctx,
                "SG004",
                "Delegatecall to a user-controlled target",
                "high",
                cf.stmt.line,
                f"delegatecall runs foreign code with this contract's storage and balance, and {cf.reason}. "
                "An attacker can point it at their own contract and overwrite owner variables or "
                "selfdestruct this contract.",
                "Only delegatecall to a fixed, audited address set at deployment.",
                fixes.delegatecall_fix(""),
            )
        )
    return out


def selfdestruct(ctx: FunctionContext) -> list[Finding]:
    if ctx.has_access_control or ctx.has_initializer_guard:
        return []
    return [
        _f(
            ctx,
            "SG005",
            "Unprotected selfdestruct",
            "high",
            st.line,
            f"{ctx.fn.name}() can be called by anyone and destroys the contract, sending its balance to a "
            "chosen address. A msg.sender check that only compares the caller to their own balance is not access control.",
            "Restrict the function to the owner (or remove selfdestruct, which is deprecated).",
            fixes.access_control_fix(ctx.unit, ctx.fn),
        )
        for st in ctx.selfdestructs[:1]
    ]


def missing_access_control(ctx: FunctionContext) -> list[Finding]:
    if ctx.has_access_control:
        return []
    ops = ctx.privileged_ops
    if not ops:
        return []
    ops = sorted(ops, key=lambda p: p.severity != "high")
    p = ops[0]
    line = p.stmt.line if p.stmt else ctx.fn.line
    return [
        _f(
            ctx,
            "SG006",
            "Missing access control on privileged function",
            p.severity,
            line,
            f"{ctx.fn.name}() is public and has no owner/role check, yet {p.reason}. Anyone can call it.",
            "Add an access-control modifier (onlyOwner, a role check) to the function.",
            fixes.access_control_fix(ctx.unit, ctx.fn),
        )
    ]


def integer_overflow(ctx: FunctionContext) -> list[Finding]:
    stmts = ctx.arithmetic
    if not stmts:
        return []
    from .analysis import overflow_mode

    mode = overflow_mode(ctx.unit)
    sev = "medium" if mode == "definite" else "low"
    pragma = ctx.unit.pragmas[0].version
    return [
        _f(
            ctx,
            "SG007",
            "Integer overflow/underflow (no checked arithmetic)",
            sev,
            stmts[0].line,
            f"The pragma ({pragma}) allows Solidity before 0.8, where + - * wrap around silently, and no SafeMath "
            f"is used. {ctx.fn.name}() does arithmetic on line {stmts[0].line}; a huge value or a subtraction "
            "below zero can wrap and corrupt balances."
            + ("" if mode == "definite" else " (Low: the range also admits 0.8+, where this is checked.)"),
            "Compile with Solidity >=0.8 (checked arithmetic) or wrap operations in SafeMath.",
            "pragma solidity 0.8.24;  // checked arithmetic by default\n"
            "// or, on older compilers: using SafeMath for uint256; x = x.sub(y);",
        )
    ]


def timestamp(ctx: FunctionContext) -> list[Finding]:
    uses = ctx.timestamp_uses
    if not uses:
        return []
    best = sorted(uses, key=lambda u: u.severity != "medium")[0]
    return [
        _f(
            ctx,
            "SG008",
            "Block timestamp dependence",
            best.severity,
            best.stmt.line,
            f"block.timestamp is {best.reason}. Validators can shift the timestamp by several seconds, "
            "so outcomes that depend on exact values or on it as randomness can be influenced.",
            "Do not use timestamps for randomness or exact-equality checks; use a verifiable randomness "
            "source (e.g. Chainlink VRF) and keep time windows coarse.",
            "// use ranges with a safety margin, never == on time\n"
            "require(block.timestamp >= start + 15 minutes, \"too early\");",
        )
    ]


def unbounded_loop(ctx: FunctionContext) -> list[Finding]:
    if ctx.is_readonly:
        return []
    out = []
    for lp in ctx.loops[:1]:
        out.append(
            _f(
                ctx,
                "SG010",
                "Unbounded loop over a growing array",
                "high" if lp.external_call else "medium",
                lp.line,
                f"The loop on line {lp.line} iterates over '{lp.array}', which anyone can grow"
                + (", and makes external calls inside the loop. One failing receiver blocks everyone's payout"
                   if lp.external_call else "")
                + ". Once the array is large enough the transaction exceeds the block gas limit and the function "
                "can never succeed again (denial of service).",
                "Process the array in bounded batches, or switch to a pull-payment pattern.",
                fixes.LOOP_FIX,
            )
        )
    return out


FUNCTION_DETECTORS: list[Callable[[FunctionContext], list[Finding]]] = [
    reentrancy,
    tx_origin,
    unchecked_call,
    delegatecall,
    selfdestruct,
    missing_access_control,
    integer_overflow,
    timestamp,
    unbounded_loop,
]


def floating_pragma(unit: SourceUnit) -> list[Finding]:
    if not unit.pragmas:
        return [
            Finding(
                "SG009", "Missing pragma", "low", unit.path, 1, None, None,
                "The file has no 'pragma solidity' line, so it can be compiled with any compiler version, "
                "including ones with known bugs.",
                "Add a pinned pragma.", "pragma solidity 0.8.24;",
            )
        ]
    out = []
    for p in unit.pragmas:
        if is_floating(p.version):
            out.append(
                Finding(
                    "SG009", "Floating pragma", "low", unit.path, p.line, None, None,
                    f"'pragma solidity {p.version};' accepts many compiler versions, so the code you tested "
                    "may not be the code that gets deployed.",
                    "Pin the exact compiler version you tested with.", fixes.pin_pragma(p.version),
                )
            )
    return out


DETECTOR_INFO = [
    ("SG001", "Reentrancy", "high", "low-level call followed by a state update"),
    ("SG002", "tx.origin authorization", "high", "tx.origin compared for access control"),
    ("SG003", "Unchecked low-level call", "medium", "call/send/delegatecall result ignored"),
    ("SG004", "Delegatecall to user-controlled target", "high", "target is a parameter, msg.sender or a freely settable variable"),
    ("SG005", "Unprotected selfdestruct", "high", "selfdestruct reachable without an access check"),
    ("SG006", "Missing access control", "high/medium", "public function changes owner/admin state, drains the balance or mints without a check"),
    ("SG007", "Integer overflow/underflow", "medium/low", "arithmetic with pragma <0.8 and no SafeMath"),
    ("SG008", "Timestamp dependence", "medium/low", "block.timestamp/now as randomness or exact comparison"),
    ("SG009", "Floating or missing pragma", "low", "compiler version not pinned"),
    ("SG010", "Unbounded loop", "high/medium", "loop bounded by a growing storage array or counter"),
]
