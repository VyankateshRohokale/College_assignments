"""Run every check over a project and collect one ScanResult."""

from __future__ import annotations

from pathlib import Path

from .checks_code import check_imports, check_unit, gather
from .checks_notebook import check_notebook
from .checks_project import check_project
from .deps import read_declared
from .models import RANK, RULES, Finding, ScanResult
from .project import load


def scan(target: Path) -> ScanResult:
    project = load(Path(target))
    declared = read_declared(project)
    shared = gather(project)

    findings: list[Finding] = []
    for unit in project.units:
        for cell in unit.cells:
            if cell.tree is None and cell.parse_error:
                r = RULES["RC099"]
                findings.append(Finding("RC099", r.severity, unit.path, 1,
                                        f"Skipped: {cell.parse_error[:120]}", r.fix, cell.index))
        findings.extend(check_unit(unit, project, declared, shared))
        if unit.kind == "ipynb":
            findings.extend(check_notebook(unit))
    findings.extend(check_imports(project, declared, shared))
    findings.extend(check_project(project, declared))

    seen = set()
    unique: list[Finding] = []
    for f in findings:
        key = (f.rule_id, f.file, f.cell, f.line, f.message)
        if key not in seen:
            seen.add(key)
            unique.append(f)
    unique.sort(key=lambda f: (-RANK[f.severity], f.rule_id, f.file, f.cell or 0, f.line))

    notes = []
    if project.single_file:
        notes.append("Only one file was given, so project-level checks (dependencies, README, license, data files) were skipped. "
                     "Scan the whole folder for the full check.")
    notes.extend(f"Skipped {s}" for s in project.skipped)
    return ScanResult(
        target=str(target),
        files_scanned=len(project.units) + len(project.dep_files) + len(project.env_files)
        + (1 if project.pyproject else 0) + len(project.readmes),
        findings=unique,
        single_file=project.single_file,
        notes=notes,
    )
