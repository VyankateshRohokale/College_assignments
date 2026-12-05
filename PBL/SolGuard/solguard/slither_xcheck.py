"""Optional cross-check against Slither. Never required: without it the scan just notes that."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from .findings import Finding

SLITHER_TO_SG = {
    "reentrancy-eth": "SG001",
    "reentrancy-no-eth": "SG001",
    "reentrancy-benign": "SG001",
    "tx-origin": "SG002",
    "unchecked-lowlevel": "SG003",
    "unchecked-send": "SG003",
    "controlled-delegatecall": "SG004",
    "suicidal": "SG005",
    "arbitrary-send-eth": "SG006",
    "unprotected-upgrade": "SG006",
    "timestamp": "SG008",
    "solc-version": "SG009",
    "pragma": "SG009",
    "calls-loop": "SG010",
    "costly-loop": "SG010",
}


def parse_slither_json(raw: str) -> list[dict]:
    """Reduce Slither's JSON to [{check, file, function, lines}] using only fields we need."""
    data = json.loads(raw)
    out = []
    for det in (data.get("results") or {}).get("detectors") or []:
        for el in det.get("elements") or []:
            sm = el.get("source_mapping") or {}
            out.append(
                {
                    "check": det.get("check", ""),
                    "file": Path(sm.get("filename_relative") or sm.get("filename_short") or "").name,
                    "function": el.get("name") if el.get("type") == "function" else None,
                    "lines": sm.get("lines") or [],
                }
            )
    return out


def run_slither(target: str, timeout: int = 300) -> Optional[list[dict]]:
    exe = shutil.which("slither")
    if not exe:
        return None
    proc = subprocess.run([exe, target, "--json", "-"], capture_output=True, text=True, timeout=timeout)
    if not proc.stdout.strip():
        return []
    return parse_slither_json(proc.stdout)


def annotate(findings: list[Finding], slither: list[dict]) -> int:
    """Mark each finding 'confirmed' or 'not reported'. Returns the number confirmed."""
    confirmed = 0
    for f in findings:
        name = Path(f.file).name
        hit = False
        for s in slither:
            if SLITHER_TO_SG.get(s["check"]) != f.id or s["file"] != name:
                continue
            if f.line in s["lines"] or (s["function"] and s["function"].split("(")[0] == f.function):
                hit = True
                break
        f.slither = "confirmed" if hit else "not reported"
        confirmed += hit
    return confirmed
