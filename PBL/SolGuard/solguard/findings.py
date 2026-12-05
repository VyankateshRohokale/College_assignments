"""Finding record and severity helpers."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

SEVERITIES = ("info", "low", "medium", "high")
RANK = {s: i for i, s in enumerate(SEVERITIES)}


@dataclass
class Finding:
    id: str
    title: str
    severity: str
    file: str
    line: int
    contract: Optional[str]
    function: Optional[str]
    description: str
    fix: str
    snippet: str = ""
    ml_score: Optional[float] = None  # estimated P(function is vulnerable); None if not function-level
    ml_verdict: Optional[str] = None  # "likely" | "unlikely" | None
    slither: Optional[str] = None  # "confirmed" | "not reported" | None

    def to_dict(self) -> dict:
        d = asdict(self)
        if d["ml_score"] is not None:
            d["ml_score"] = round(d["ml_score"], 3)
        return d

    @property
    def where(self) -> str:
        if self.contract and self.function:
            return f"{self.contract}.{self.function}"
        return self.contract or ""
