"""Render a ScanResult as text, JSON or Markdown."""
from __future__ import annotations

import json
from collections import Counter

from . import __version__
from .findings import SEVERITIES, Finding
from .scanner import ScanResult


def severity_counts(findings: list[Finding]) -> dict[str, int]:
    c = Counter(f.severity for f in findings)
    return {s: c.get(s, 0) for s in reversed(SEVERITIES)}


def _ml_text(f: Finding) -> str:
    if f.ml_score is None:
        return ""
    return f"ML: {f.ml_score:.0%} likely vulnerable ({f.ml_verdict})"


def to_json(res: ScanResult) -> str:
    return json.dumps(
        {
            "tool": "solguard",
            "version": __version__,
            "files_scanned": len(res.files),
            "summary": severity_counts(res.findings),
            "findings": [f.to_dict() for f in res.findings],
            "errors": res.errors,
        },
        indent=2,
    )


def to_text(res: ScanResult, snippets: bool = True) -> str:
    out: list[str] = []
    for f in res.findings:
        out.append(f"[{f.severity.upper()}] {f.id} {f.title}")
        out.append(f"  {f.file}:{f.line}" + (f"  ({f.where})" if f.where else ""))
        out.append(f"  {f.description}")
        out.append(f"  Fix: {f.fix}")
        extra = "  ".join(x for x in (_ml_text(f), f"Slither: {f.slither}" if f.slither else "") if x)
        if extra:
            out.append(f"  {extra}")
        if snippets and f.snippet:
            out.append("  Suggested code:")
            out.extend("    | " + l for l in f.snippet.splitlines())
        out.append("")
    for e in res.errors:
        out.append(f"error: {e}")
    c = severity_counts(res.findings)
    out.append(
        f"Scanned {len(res.files)} file(s): {len(res.findings)} finding(s) "
        + "(" + ", ".join(f"{n} {s}" for s, n in c.items() if n) + ")"
        if res.findings
        else f"Scanned {len(res.files)} file(s): no findings"
    )
    if res.slither_note:
        out.append(res.slither_note)
    return "\n".join(out)


def to_markdown(res: ScanResult, snippets: bool = True) -> str:
    c = severity_counts(res.findings)
    out = [
        "# SolGuard report",
        "",
        f"Files scanned: **{len(res.files)}** | Findings: **{len(res.findings)}** "
        + "(" + ", ".join(f"{n} {s}" for s, n in c.items() if n) + ")"
        if res.findings
        else f"Files scanned: **{len(res.files)}** | No findings",
        "",
    ]
    if res.findings:
        out += ["| Severity | ID | Title | Location | ML |", "|---|---|---|---|---|"]
        for f in res.findings:
            ml = f"{f.ml_score:.0%}" if f.ml_score is not None else "n/a"
            out.append(f"| {f.severity} | {f.id} | {f.title} | `{f.file}:{f.line}` | {ml} |")
        out.append("")
    for f in res.findings:
        out += [f"## {f.id} {f.title} ({f.severity})", "", f"`{f.file}:{f.line}` {f.where}", "", f.description, "", f"**Fix:** {f.fix}", ""]
        if f.ml_score is not None:
            out += [f"_{_ml_text(f)}_", ""]
        if f.slither:
            out += [f"_Slither: {f.slither}_", ""]
        if snippets and f.snippet:
            out += ["```solidity", f.snippet, "```", ""]
    for e in res.errors:
        out.append(f"> error: {e}")
    if res.slither_note:
        out.append(f"> {res.slither_note}")
    return "\n".join(out)


def render(res: ScanResult, fmt: str, snippets: bool = True) -> str:
    if fmt == "json":
        return to_json(res)
    if fmt == "md":
        return to_markdown(res, snippets)
    return to_text(res, snippets)
