from __future__ import annotations

import json

from .models import SEVERITIES, ScanResult


def _summary(result: ScanResult) -> str:
    counts = result.to_dict()["counts"]
    parts = [f"{counts[s]} {s}" for s in reversed(SEVERITIES) if counts[s]]
    return ", ".join(parts) or "no findings"


def render_text(result: ScanResult) -> str:
    out = [
        f"SkillGuard report for {result.target}",
        f"Risk score: {result.score}/100 ({result.rating})   files scanned: {result.files_scanned}   findings: {_summary(result)}",
        "",
    ]
    for f in result.findings:
        out += [
            f"[{f.severity.upper()}] {f.rule_id} {f.file}:{f.line}",
            f"    why: {f.message}",
            f"    fix: {f.fix}",
            "",
        ]
    if not result.findings:
        out.append("No issues found. This is a static scan; it does not prove a skill is safe.")
    return "\n".join(out).rstrip() + "\n"


def render_json(result: ScanResult) -> str:
    return json.dumps(result.to_dict(), indent=2) + "\n"


def render_md(result: ScanResult) -> str:
    out = [
        "## SkillGuard report",
        "",
        f"**Target:** `{result.target}`  ",
        f"**Risk score:** {result.score}/100 ({result.rating})  ",
        f"**Files scanned:** {result.files_scanned}  **Findings:** {_summary(result)}",
        "",
    ]
    if result.findings:
        out += ["| Severity | Rule | Location | Why | Fix |", "|---|---|---|---|---|"]
        for f in result.findings:
            cell = lambda s: s.replace("|", "\\|").replace("\n", " ")
            out.append(f"| {f.severity.upper()} | {f.rule_id} | `{f.file}:{f.line}` | {cell(f.message)} | {cell(f.fix)} |")
    else:
        out.append("No issues found. This is a static scan; it does not prove a skill is safe.")
    return "\n".join(out) + "\n"


RENDERERS = {"text": render_text, "json": render_json, "md": render_md}
