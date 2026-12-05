"""Render a ScanResult as text, JSON or Markdown."""

from __future__ import annotations

import json

from .models import ScanResult


def where(f) -> str:
    cell = f" cell {f.cell}" if f.cell is not None else ""
    line = f":{f.line}" if f.line else ""
    return f"{f.file}{cell}{line}"


def render_text(r: ScanResult) -> str:
    lines = [f"ReproCheck report for {r.target}",
             f"Reproducibility score: {r.score}/100 ({r.rating})   files read: {r.files_scanned}   findings: {len(r.findings)}"]
    lines += [f"note: {n}" for n in r.notes]
    if not r.findings:
        lines += ["", "No issues found. This is a static check; it does not prove the results are correct."]
        return "\n".join(lines) + "\n"
    lines.append("")
    top = r.checklist()
    if top:
        lines.append("Top fixes (most points first):")
        for i, c in enumerate(top, start=1):
            lines.append(f"  {i}. +{c.points} pts  {c.title} ({c.count}x): {c.fix}")
        lines.append("")
    for f in r.findings:
        lines.append(f"[{f.severity.upper()}] {f.rule_id} {f.title}  {where(f)}")
        lines.append(f"    why: {f.message}")
        lines.append(f"    fix: {f.fix}")
        lines.append("")
    return "\n".join(lines)


def render_json(r: ScanResult) -> str:
    return json.dumps(r.to_dict(), indent=2) + "\n"


def render_md(r: ScanResult) -> str:
    out = [f"# ReproCheck report", "", f"- **Target:** `{r.target}`",
           f"- **Reproducibility score:** {r.score}/100 ({r.rating})",
           f"- **Files read:** {r.files_scanned}  |  **Findings:** {len(r.findings)}", ""]
    out += [f"> {n}" for n in r.notes]
    if r.notes:
        out.append("")
    top = r.checklist()
    if top:
        out += ["## Top fixes", ""]
        out += [f"{i}. **+{c.points} pts** {c.title} ({c.count}x): {c.fix}" for i, c in enumerate(top, start=1)]
        out.append("")
    out += ["## Findings", ""]
    if not r.findings:
        out.append("No issues found. This is a static check; it does not prove the results are correct.")
    for f in r.findings:
        out += [f"### {f.severity.upper()} {f.rule_id}: {f.title}", f"`{where(f)}`", "",
                f"- **Why:** {f.message}", f"- **Fix:** {f.fix}", ""]
    return "\n".join(out) + "\n"


RENDERERS = {"text": render_text, "json": render_json, "md": render_md}
