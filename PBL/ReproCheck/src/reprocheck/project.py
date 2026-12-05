"""Load a research project from disk: find the files, read notebooks as JSON, parse code with ast.

Nothing here ever executes the project's code. Notebooks are read as plain JSON; Python is only parsed.
"""

from __future__ import annotations

import ast
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "env", ".env", "node_modules", "__pycache__",
             ".ipynb_checkpoints", "build", "dist", "site-packages", ".tox", ".mypy_cache", ".pytest_cache"}
MAX_FILES = 5000
MAX_PY_BYTES = 2 * 1024 * 1024
MAX_NB_BYTES = 10 * 1024 * 1024

DEP_FILE_RE = re.compile(r"^requirements[\w.\-]*\.txt$", re.I)
README_RE = re.compile(r"^readme(\.\w+)?$", re.I)
LICENSE_RE = re.compile(r"^(license|licence|copying)(\.\w+)?$", re.I)
ENV_FILE_NAMES = {"environment.yml", "environment.yaml", "conda.yml", "conda.yaml"}
PYVER_FILE_NAMES = {".python-version", "runtime.txt"}

# IPython syntax that is not valid Python: line magics and shell escapes.
_MAGIC_LINE = re.compile(r"^(\s*)[%!].*$")
_ASSIGN_MAGIC = re.compile(r"^(\s*[\w.,\s\[\]]+?=\s*)[%!].*$")
_WRAPPING_CELL_MAGICS = {"time", "timeit", "capture", "prun", "debug"}


@dataclass
class Cell:
    index: int | None            # 1-based cell number for notebooks, None for plain .py files
    source: str
    tree: ast.Module | None      # None when the cell is not Python or could not be parsed
    execution_count: int | None = None
    parse_error: str | None = None


@dataclass
class CodeUnit:
    path: str                    # path relative to the project root, with / separators
    kind: str                    # "py" or "ipynb"
    cells: list[Cell]
    pip_lines: list[tuple[int, int, str]] = field(default_factory=list)   # (cell, line, text) of !pip / %pip install
    shell_lines: list[str] = field(default_factory=list)                  # other !commands (wget, curl ...)


@dataclass
class Project:
    root: Path
    single_file: bool
    units: list[CodeUnit] = field(default_factory=list)
    dep_files: list[Path] = field(default_factory=list)       # requirements*.txt
    pyproject: Path | None = None
    env_files: list[Path] = field(default_factory=list)
    pipfile: Path | None = None
    setup_files: list[Path] = field(default_factory=list)     # setup.py / setup.cfg
    pyver_files: list[Path] = field(default_factory=list)
    readmes: list[Path] = field(default_factory=list)
    licenses: list[Path] = field(default_factory=list)
    all_files: set[str] = field(default_factory=set)          # every relative path seen (for existence checks)
    skipped: list[str] = field(default_factory=list)

    def rel(self, p: Path) -> str:
        return p.relative_to(self.root).as_posix()

    def read_text(self, p: Path, limit: int = 1_000_000) -> str:
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read(limit)
        except OSError:
            return ""

    @property
    def readme_text(self) -> str:
        return "\n".join(self.read_text(p) for p in self.readmes)


def strip_ipython(source: str) -> tuple[str, list[tuple[int, str]], bool]:
    """Make notebook code parseable. Returns (python_source, magic_lines[(lineno, text)], is_python)."""
    lines = source.split("\n")
    magics: list[tuple[int, str]] = []
    if lines and lines[0].lstrip().startswith("%%"):
        name = lines[0].lstrip()[2:].split()[0] if lines[0].lstrip()[2:].split() else ""
        if name not in _WRAPPING_CELL_MAGICS:
            return "", [(1, lines[0])], False       # %%bash, %%html ... not Python
        magics.append((1, lines[0]))
        lines[0] = "pass"
    out = []
    for i, line in enumerate(lines, start=1):
        m = _ASSIGN_MAGIC.match(line)
        if m and not line.lstrip().startswith("#"):
            magics.append((i, line.strip()))
            out.append(m.group(1) + "None")
            continue
        m = _MAGIC_LINE.match(line)
        if m:
            magics.append((i, line.strip()))
            out.append(m.group(1) + "pass")
        else:
            out.append(line)
    return "\n".join(out), magics, True


def _parse(source: str) -> tuple[ast.Module | None, str | None]:
    try:
        return ast.parse(source), None
    except (SyntaxError, ValueError, RecursionError, MemoryError) as err:
        return None, f"{type(err).__name__}: {err}"


def load_py(path: Path, rel: str) -> CodeUnit:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as err:
        return CodeUnit(rel, "py", [Cell(None, "", None, parse_error=str(err))])
    tree, err = _parse(text)
    return CodeUnit(rel, "py", [Cell(None, text, tree, parse_error=err)])


def load_notebook(path: Path, rel: str) -> CodeUnit | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError, RecursionError):
        return CodeUnit(rel, "ipynb", [Cell(1, "", None, parse_error="not valid notebook JSON")])
    raw_cells = data.get("cells")
    if raw_cells is None and isinstance(data.get("worksheets"), list) and data["worksheets"]:   # nbformat 3
        raw_cells = data["worksheets"][0].get("cells", [])
    if not isinstance(raw_cells, list):
        return CodeUnit(rel, "ipynb", [Cell(1, "", None, parse_error="no cells found in notebook")])
    unit = CodeUnit(rel, "ipynb", [])
    for n, c in enumerate(raw_cells, start=1):
        if not isinstance(c, dict) or c.get("cell_type") != "code":
            continue
        src = c.get("source", c.get("input", ""))
        src = "".join(src) if isinstance(src, list) else str(src)
        count = c.get("execution_count", c.get("prompt_number"))
        count = count if isinstance(count, int) and not isinstance(count, bool) else None
        py, magics, is_py = strip_ipython(src)
        for lineno, text in magics:
            t = text.lstrip()
            if re.match(r"^[!%]{1,2}\s*pip\s+install\b", t, re.I):
                unit.pip_lines.append((n, lineno, t))
            elif t.startswith("!"):
                unit.shell_lines.append(t)
        if not is_py:
            unit.cells.append(Cell(n, "", None, count))
            continue
        tree, err = _parse(py)
        unit.cells.append(Cell(n, py, tree, count, err))
    return unit


def load(target: Path) -> Project:
    target = target.expanduser()
    if target.is_file():
        root = target.parent.resolve()
        proj = Project(root=root, single_file=True)
        _add_code_file(proj, target.resolve())
        return proj

    root = target.resolve()
    proj = Project(root=root, single_file=False)
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        for name in sorted(filenames):
            count += 1
            if count > MAX_FILES:
                proj.skipped.append(f"stopped after {MAX_FILES} files")
                return proj
            p = Path(dirpath) / name
            if p.is_symlink():
                continue
            proj.all_files.add(p.relative_to(root).as_posix())
            lower = name.lower()
            is_top = p.parent == root
            if lower.endswith((".py", ".ipynb")):
                _add_code_file(proj, p)
            elif DEP_FILE_RE.match(name):
                proj.dep_files.append(p)
            elif lower == "pyproject.toml" and is_top:
                proj.pyproject = p
            elif lower in ENV_FILE_NAMES and is_top:
                proj.env_files.append(p)
            elif lower == "pipfile" and is_top:
                proj.pipfile = p
            elif lower in ("setup.py", "setup.cfg") and is_top:
                proj.setup_files.append(p)
            elif lower in PYVER_FILE_NAMES and is_top:
                proj.pyver_files.append(p)
            elif README_RE.match(name) and is_top:
                proj.readmes.append(p)
            elif LICENSE_RE.match(name) and is_top:
                proj.licenses.append(p)
    return proj


def _add_code_file(proj: Project, p: Path) -> None:
    rel = proj.rel(p)
    if p.suffix.lower() == ".ipynb":
        if p.stat().st_size > MAX_NB_BYTES:
            proj.skipped.append(f"{rel} (notebook larger than {MAX_NB_BYTES // (1024 * 1024)} MB)")
            return
        unit = load_notebook(p, rel)
    elif p.suffix.lower() == ".py":
        if p.stat().st_size > MAX_PY_BYTES:
            proj.skipped.append(f"{rel} (file larger than {MAX_PY_BYTES // (1024 * 1024)} MB)")
            return
        unit = load_py(p, rel)
    else:
        proj.skipped.append(f"{rel} (only .py and .ipynb files can be checked)")
        return
    if unit:
        proj.units.append(unit)
