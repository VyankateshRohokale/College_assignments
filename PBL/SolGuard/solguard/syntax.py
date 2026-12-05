"""Plain data types produced by the parser."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple, Optional


class Token(NamedTuple):
    kind: str  # ident | num | str | op
    text: str
    line: int


@dataclass
class Param:
    type_text: str
    name: str


@dataclass
class StateVar:
    name: str
    type_text: str
    line: int
    is_mapping: bool = False
    is_dynamic_array: bool = False
    constant: bool = False
    immutable: bool = False


@dataclass
class Function:
    name: str
    kind: str  # function | constructor | fallback | receive | modifier
    contract: str
    params: list[Param]
    visibility: Optional[str]
    mutability: Optional[str]
    modifiers: list[str]
    body: Optional[list[Token]]
    line: int
    end_line: int


@dataclass
class Contract:
    name: str
    kind: str  # contract | interface | library
    bases: list[str]
    line: int
    end_line: int
    state_vars: dict[str, StateVar] = field(default_factory=dict)
    functions: list[Function] = field(default_factory=list)
    modifiers: dict[str, Function] = field(default_factory=dict)
    using_safemath: bool = False


@dataclass
class Pragma:
    version: str
    line: int


@dataclass
class SourceUnit:
    path: str
    text: str
    lines: list[str]
    pragmas: list[Pragma] = field(default_factory=list)
    contracts: list[Contract] = field(default_factory=list)
    uses_safemath: bool = False

    def contract(self, name: str) -> Optional[Contract]:
        for c in self.contracts:
            if c.name == name:
                return c
        return None

    def line_text(self, line: int) -> str:
        return self.lines[line - 1] if 1 <= line <= len(self.lines) else ""

    def span(self, first: int, last: int) -> list[str]:
        return [self.line_text(n) for n in range(first, last + 1)]
