"""A small Solidity tokenizer. No compiler needed; comments are blanked, line numbers kept."""
from __future__ import annotations

import re

from .syntax import Token

_COMMENT_OR_STRING = re.compile(
    r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.S
)

_TOKEN = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<str>(?:hex|unicode)?"(?:\\.|[^"\\\n])*"|(?:hex|unicode)?'(?:\\.|[^'\\\n])*')
  | (?P<num>0[xX][0-9a-fA-F_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?)
  | (?P<ident>[A-Za-z_$][A-Za-z0-9_$]*)
  | (?P<op>>>>=|<<=|>>=|>>>|\*\*|\+\+|--|\+=|-=|\*=|/=|%=|\|=|&=|\^=|==|!=|<=|>=|&&|\|\||<<|>>|=>|->|:=|.)
    """,
    re.X | re.S,
)


def strip_comments(text: str) -> str:
    """Replace comments with spaces (newlines kept) so offsets and line numbers stay valid."""

    def blank(m: re.Match) -> str:
        s = m.group(0)
        if s.startswith("//") or s.startswith("/*"):
            return re.sub(r"[^\n]", " ", s)
        return s

    return _COMMENT_OR_STRING.sub(blank, text)


def tokenize(clean: str) -> list[Token]:
    tokens: list[Token] = []
    line = 1
    for m in _TOKEN.finditer(clean):
        kind = m.lastgroup
        text = m.group(0)
        if kind == "ws":
            line += text.count("\n")
            continue
        tokens.append(Token(kind, text, line))
        line += text.count("\n")
    return tokens
