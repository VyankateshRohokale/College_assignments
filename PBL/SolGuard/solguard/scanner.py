"""Collect files, run detectors, annotate with ML scores, sort."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .analysis import iter_contexts
from .detectors import FUNCTION_DETECTORS, floating_pragma
from .findings import RANK, Finding
from .parser import parse

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "out", "artifacts", "cache"}


@dataclass
class ScanResult:
    files: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    ml_used: bool = False
    slither_note: str = ""


def collect_files(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            for root, dirs, files in os.walk(path):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                out.extend(Path(root) / f for f in sorted(files) if f.endswith(".sol"))
        elif path.is_file():
            out.append(path)
        else:
            raise FileNotFoundError(f"no such file or directory: {p}")
    return out


def scan_source(text: str, path: str = "<memory>", use_ml: bool = True) -> list[Finding]:
    unit = parse(text, path)
    scorer = None
    if use_ml:
        from .ml import get_scorer

        scorer = None  # created lazily, only if something is found
    findings: list[Finding] = list(floating_pragma(unit))
    for ctx in iter_contexts(unit):
        found = [f for det in FUNCTION_DETECTORS for f in det(ctx)]
        if not found:
            continue
        if use_ml:
            scorer = scorer or get_scorer()
            p = scorer.score(ctx)
            from .ml import THRESHOLD

            for f in found:
                f.ml_score = p
                f.ml_verdict = "likely" if p >= THRESHOLD else "unlikely"
        findings.extend(found)
    return findings


def sort_findings(findings: list[Finding]) -> list[Finding]:
    return sorted(
        findings,
        key=lambda f: (-RANK[f.severity], -(f.ml_score if f.ml_score is not None else -1), f.file, f.line, f.id),
    )


def scan_paths(paths: list[str], use_ml: bool = True) -> ScanResult:
    res = ScanResult(ml_used=use_ml)
    for f in collect_files(paths):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            res.errors.append(f"{f}: {e}")
            continue
        res.files.append(str(f))
        try:
            res.findings.extend(scan_source(text, str(f), use_ml))
        except Exception as e:  # a parser surprise in one file must not stop the scan
            res.errors.append(f"{f}: analysis failed ({type(e).__name__}: {e})")
    res.findings = sort_findings(res.findings)
    return res
