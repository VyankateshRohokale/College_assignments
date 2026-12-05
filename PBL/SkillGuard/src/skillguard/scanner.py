"""Walks a skill folder, MCP config or single file and runs the rules."""

from __future__ import annotations

from pathlib import Path

from . import rules
from .models import RANK, Finding, ScanResult

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".idea", ".vscode"}
MAX_BYTES = 1_000_000

MD_EXT = {".md", ".markdown", ".txt"}
SCRIPT_EXT = {".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".rb", ".ps1", ".pl"}
CONFIG_EXT = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}


def classify(path: Path, head: str) -> str | None:
    ext = path.suffix.lower()
    if ext in MD_EXT:
        return "md"
    if ext in SCRIPT_EXT:
        return "script"
    if ext in CONFIG_EXT:
        return "config"
    if not ext and head.startswith("#!"):
        return "script"
    return None


def _iter_files(root: Path):
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*")):
        if path.is_file() and not (set(path.relative_to(root).parts[:-1]) & SKIP_DIRS):
            yield path


def scan_file(path: Path, display: str) -> list[Finding] | None:
    """Return findings, or None if the file is skipped (binary, too big, unknown type)."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        text = path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None
    kind = classify(path, text[:2])
    if kind is None:
        return None

    raw_lines = text.splitlines()
    numbered = list(enumerate(raw_lines, 1))
    found: list[Finding] = []
    found += rules.check_unicode(display, numbered)
    found += rules.check_lines(display, kind, raw_lines)

    if kind == "md":
        found += rules.check_injection(display, numbered)
        found += rules.check_hidden_comments(display, text)
        found += rules.check_frontmatter(display, raw_lines)
    elif kind == "script":
        found += rules.check_exfiltration(display, numbered)
    elif path.suffix.lower() == ".json":
        data = rules.load_json(text)
        if rules.is_mcp_config(data):
            found += rules.check_mcp(display, data, raw_lines)
    return found


def scan(target: str | Path) -> ScanResult:
    root = Path(target)
    base = root.parent if root.is_file() else root
    best: dict[tuple[str, str, int], Finding] = {}
    scanned = 0
    for path in _iter_files(root):
        display = str(path.relative_to(base))
        result = scan_file(path, display)
        if result is None:
            continue
        scanned += 1
        for f in result:
            key = (f.rule_id, f.file, f.line)
            if key not in best or RANK[f.severity] > RANK[best[key].severity]:
                best[key] = f
    ordered = sorted(best.values(), key=lambda f: (-RANK[f.severity], f.file, f.line, f.rule_id))
    return ScanResult(target=str(target), files_scanned=scanned, findings=ordered)
