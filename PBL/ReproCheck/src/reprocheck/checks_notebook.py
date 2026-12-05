"""Notebook checks: execution order, hidden state, and variables used before they are defined.

A notebook is read as JSON. Cells are never run. "Hidden state" means the saved results depended on cells
being run in an order the file does not show.
"""

from __future__ import annotations

import ast
import builtins

from .checks_code import make
from .models import Finding
from .project import Cell, CodeUnit

NOTEBOOK_INJECTED = {"get_ipython", "display", "In", "Out", "_", "__", "___", "_i", "_ii", "_iii", "exit", "quit",
                     "__file__", "__name__", "__builtins__"}
BUILTINS = set(dir(builtins)) | NOTEBOOK_INJECTED


def _non_empty(cell: Cell) -> bool:
    return bool(cell.source.strip()) and any(not ln.strip().startswith("#") and ln.strip() for ln in cell.source.splitlines())


def check_notebook(unit: CodeUnit) -> list[Finding]:
    out: list[Finding] = []
    cells = [c for c in unit.cells if c.index is not None and _non_empty(c)]
    if not cells:
        return out
    executed = [c for c in cells if c.execution_count is not None]

    if not executed:
        out.append(make("RC040", unit, cells[0].index, 1,
                        f"None of the {len(cells)} code cell(s) has been run; the notebook was saved without outputs."))
    else:
        counts = [c.execution_count for c in executed]
        # order: counts must strictly increase down the file
        for prev, cur in zip(executed, executed[1:]):
            if cur.execution_count <= prev.execution_count:
                out.append(make("RC041", unit, cur.index, 1,
                                f"Cell {cur.index} was run as #{cur.execution_count} but the cell above it was run as "
                                f"#{prev.execution_count}: the cells were executed out of order."))
                break
        skipped = [c for c in cells if c.execution_count is None]
        if skipped:
            first = skipped[0]
            out.append(make("RC042", unit, first.index, 1,
                            f"{len(skipped)} of {len(cells)} code cell(s) were never run (first: cell {first.index})."))
        # gaps in an otherwise increasing run
        if counts == sorted(counts):
            gaps = [(a, b) for a, b in zip(counts, counts[1:]) if b - a > 1]
            if gaps or counts[0] > 1:
                if gaps:
                    msg = f"Execution numbers jump from {gaps[0][0]} to {gaps[0][1]}: cells were deleted or re-run."
                    where = next(c.index for c in executed if c.execution_count == gaps[0][1])
                else:
                    msg = f"The first run cell is #{counts[0]}, not #1: earlier cells were deleted or run in another session."
                    where = executed[0].index
                out.append(make("RC043", unit, where, 1, msg))

    out.extend(_use_before_define(unit, cells))
    return out


class _ModuleNames(ast.NodeVisitor):
    """Collect names a cell defines at module level and names it reads while the cell executes."""

    def __init__(self) -> None:
        self.defs: set[str] = set()
        self.loads: list[tuple[str, int]] = []

    # --- definitions
    def visit_FunctionDef(self, node):               # the body runs later, only the name and the header count now
        self.defs.add(node.name)
        for d in node.decorator_list:
            self.visit(d)
        for default in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
            self.visit(default)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.defs.add(node.name)
        for n in node.bases + [k.value for k in node.keywords] + node.decorator_list:
            self.visit(n)

    def visit_Lambda(self, node):
        for default in node.args.defaults:
            self.visit(default)

    def visit_Import(self, node):
        for a in node.names:
            self.defs.add(a.asname or a.name.split(".")[0])

    def visit_ImportFrom(self, node):
        for a in node.names:
            if a.name != "*":
                self.defs.add(a.asname or a.name)

    def visit_ExceptHandler(self, node):
        if node.name:
            self.defs.add(node.name)
        self.generic_visit(node)

    def visit_Global(self, node):
        self.defs.update(node.names)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.defs.add(node.id)
        else:
            self.loads.append((node.id, node.lineno))

    # --- comprehensions have their own scope
    def _comp(self, node):
        inner = _ModuleNames()
        for g in node.generators:
            inner.visit(g.target)
        bound = set(inner.defs)
        local = _ModuleNames()
        for g in node.generators:
            local.visit(g.iter)
            for cond in g.ifs:
                local.visit(cond)
        for part in ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]):
            local.visit(part)
        self.loads.extend((n, ln) for n, ln in local.loads if n not in bound)
        self.defs |= {n for n in local.defs if n not in bound}

    visit_ListComp = visit_SetComp = visit_GeneratorExp = visit_DictComp = _comp


def _use_before_define(unit: CodeUnit, cells: list[Cell]) -> list[Finding]:
    scans: list[tuple[Cell, _ModuleNames]] = []
    for c in cells:
        if c.tree is None:
            continue
        v = _ModuleNames()
        for stmt in c.tree.body:
            v.visit(stmt)
        scans.append((c, v))
    out: list[Finding] = []
    defined_so_far: set[str] = set()
    for i, (cell, v) in enumerate(scans):
        available = defined_so_far | v.defs
        later: dict[str, int] = {}
        for c2, v2 in scans[i + 1:]:
            for n in v2.defs:
                later.setdefault(n, c2.index)
        reported: set[str] = set()
        for name, line in v.loads:
            if name in available or name in BUILTINS or name in reported:
                continue
            if name in later:
                reported.add(name)
                out.append(make("RC044", unit, cell.index, line,
                                f"`{name}` is used in cell {cell.index} but only defined in cell {later[name]}."))
        defined_so_far |= v.defs
    return out
