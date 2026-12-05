"""Project-level checks: dependency pinning, Python version, README, license."""

from __future__ import annotations

import re
from pathlib import Path

from .deps import Declared
from .models import RULES, Finding
from .project import Project

RUN_WORDS = re.compile(r"(pip install|conda (env|install|create)|python3? |jupyter|how to run|usage|getting started|"
                       r"quick ?start|reproduce|reproducing|run the|install|make |docker|poetry|pipenv|```)", re.I)
PY_IN_README = re.compile(r"python\s*(3(\.\d+)*|>=|==|~=)", re.I)


def _f(rule_id: str, file: str, line: int, message: str, severity: str | None = None) -> Finding:
    r = RULES[rule_id]
    return Finding(rule_id, severity or r.severity, file, line, message, r.fix)


def check_project(project: Project, declared: Declared) -> list[Finding]:
    if project.single_file:
        return []
    out: list[Finding] = []
    has_code = any(u.cells for u in project.units)

    # RC003: version pinning
    for dep in declared.deps:
        state = dep.pin_state
        if state == "unpinned":
            out.append(_f("RC003", dep.file, dep.line, f"`{dep.raw}` has no version, so any release will be installed."))
        elif state == "lower-bound":
            out.append(_f("RC003", dep.file, dep.line,
                          f"`{dep.raw}{dep.spec}` only sets a minimum; a newer release can change results.", "low"))

    # RC004: python version
    if has_code and not declared.python_version:
        readme = project.readme_text
        if not PY_IN_README.search(readme):
            out.append(_f("RC004", "(project)", 0, "Nothing states which Python version the project needs."))

    # RC060: README
    if has_code:
        if not project.readmes:
            out.append(_f("RC060", "(project)", 0, "The project has no README file."))
        elif not RUN_WORDS.search(project.readme_text):
            out.append(_f("RC060", project.rel(project.readmes[0]), 1,
                          "The README does not say how to install or run the project."))

    # RC080: license
    pyproj_license = False
    if project.pyproject:
        pyproj_license = bool(re.search(r"^\s*license\s*=", project.read_text(project.pyproject), re.M))
    if has_code and not project.licenses and not pyproj_license:
        out.append(_f("RC080", "(project)", 0, "There is no LICENSE file."))
    return out
