from __future__ import annotations

from dataclasses import asdict, dataclass

SEVERITIES = ("info", "low", "medium", "high", "critical")
RANK = {name: i for i, name in enumerate(SEVERITIES)}

# Weight of one finding in the risk score (combined as 1 - prod(1 - w)).
WEIGHT = {"info": 0.0, "low": 0.03, "medium": 0.12, "high": 0.35, "critical": 0.60}
MAX_PER_RULE = 2  # repeated hits of one rule stop adding to the score


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    file: str
    line: int
    message: str
    fix: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScanResult:
    target: str
    files_scanned: int
    findings: list[Finding]

    @property
    def score(self) -> int:
        seen: dict[str, int] = {}
        safe = 1.0
        for f in sorted(self.findings, key=lambda f: -RANK[f.severity]):
            seen[f.rule_id] = seen.get(f.rule_id, 0) + 1
            if seen[f.rule_id] <= MAX_PER_RULE:
                safe *= 1.0 - WEIGHT[f.severity]
        return round(100 * (1.0 - safe))

    @property
    def rating(self) -> str:
        if not self.findings:
            return "CLEAN"
        return max(self.findings, key=lambda f: RANK[f.severity]).severity.upper()

    def to_dict(self) -> dict:
        counts = {s: 0 for s in SEVERITIES}
        for f in self.findings:
            counts[f.severity] += 1
        return {
            "target": self.target,
            "score": self.score,
            "rating": self.rating,
            "files_scanned": self.files_scanned,
            "counts": counts,
            "findings": [f.to_dict() for f in self.findings],
        }
