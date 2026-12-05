"""Function-level numeric features for the ML model.

They are structural counts and flags taken from the same analysis facts the detectors use,
so the model learns how to *weigh* them, not to discover new bug classes.
"""
from __future__ import annotations

from .analysis import FunctionContext, low_level_calls, overflow_mode, state_writes

FEATURE_NAMES = [
    "n_statements",
    "n_checks",
    "n_low_calls",
    "n_ether_sends",
    "n_delegatecalls",
    "n_state_writes",
    "n_writes_after_call",
    "is_public",
    "is_payable",
    "is_readonly",
    "has_access_control",
    "has_reentrancy_guard",
    "has_initializer_guard",
    "uses_tx_origin",
    "delegatecall_flagged",
    "uses_selfdestruct",
    "uses_timestamp",
    "timestamp_risky",
    "pragma_pre08_definite",
    "pragma_pre08_possible",
    "uses_safemath",
    "n_unchecked_arith",
    "n_loops",
    "n_unbounded_loops",
    "unbounded_loop_with_call",
    "uses_msg_value",
    "n_unchecked_calls",
    "n_privileged_ops",
    "sends_contract_balance",
    "n_msg_sender",
    "is_fallback_or_receive",
]


def function_features(ctx: FunctionContext) -> list[float]:
    stmts = ctx.stmts
    all_toks = ctx.fn.body or []
    calls = low_level_calls(all_toks)
    writes_after_call = 0
    seen_call = False
    for s in stmts:
        if seen_call:
            writes_after_call += len(state_writes(s.tokens, ctx.writable_state))
        if any(c.kind == "call" for c in low_level_calls(s.tokens)):
            seen_call = True
    txt = [t.text for t in all_toks]
    mode = overflow_mode(ctx.unit)
    f = {
        "n_statements": len(stmts),
        "n_checks": sum(1 for s in stmts if s.head in ("require", "assert", "revert")),
        "n_low_calls": sum(1 for c in calls if c.kind == "call"),
        "n_ether_sends": sum(1 for c in calls if c.kind in ("send", "transfer")),
        "n_delegatecalls": sum(1 for c in calls if c.kind in ("delegatecall", "callcode")),
        "n_state_writes": sum(len(state_writes(s.tokens, ctx.writable_state)) for s in stmts),
        "n_writes_after_call": writes_after_call,
        "is_public": ctx.is_public,
        "is_payable": ctx.fn.mutability == "payable",
        "is_readonly": ctx.is_readonly,
        "has_access_control": ctx.has_access_control,
        "has_reentrancy_guard": ctx.has_reentrancy_guard,
        "has_initializer_guard": ctx.has_initializer_guard,
        "uses_tx_origin": bool(ctx.tx_origin_uses),
        "delegatecall_flagged": bool(ctx.delegatecalls),
        "uses_selfdestruct": bool(ctx.selfdestructs),
        "uses_timestamp": any(
            txt[i : i + 3] == ["block", ".", "timestamp"] for i in range(len(txt) - 2)
        )
        or "now" in txt,
        "timestamp_risky": any(u.severity == "medium" for u in ctx.timestamp_uses),
        "pragma_pre08_definite": mode == "definite",
        "pragma_pre08_possible": mode == "possible",
        "uses_safemath": ctx.unit.uses_safemath or ctx.contract.using_safemath,
        "n_unchecked_arith": len(ctx.arithmetic),
        "n_loops": sum(1 for t in all_toks if t.text in ("for", "while")),
        "n_unbounded_loops": len(ctx.loops),
        "unbounded_loop_with_call": any(lp.external_call for lp in ctx.loops),
        "uses_msg_value": "value" in txt and "msg" in txt,
        "n_unchecked_calls": len(ctx.unchecked_calls),
        "n_privileged_ops": len(ctx.privileged_ops) if not ctx.has_access_control else 0,
        "sends_contract_balance": any("this" in s.texts and "balance" in s.texts for s in stmts),
        "n_msg_sender": sum(1 for i in range(len(txt) - 2) if txt[i : i + 3] == ["msg", ".", "sender"]),
        "is_fallback_or_receive": ctx.fn.kind in ("fallback", "receive"),
    }
    return [float(f[name]) for name in FEATURE_NAMES]
