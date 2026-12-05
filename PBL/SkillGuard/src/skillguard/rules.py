"""Detection rules. Every rule yields Findings with id, severity, location, why, and fix."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Iterator

import yaml

from . import classifier
from .models import Finding

# --------------------------------------------------------------------------- #
# Simple per-line regex rules
# --------------------------------------------------------------------------- #

ALL = frozenset({"md", "script", "config"})
SCRIPT = frozenset({"script"})


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# (rule_id, severity, kinds, pattern, message, fix)
LINE_RULES = [
    ("SG020", "high", ALL,
     _re(r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z|da|k)?sh\b|\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(python3?|perl|ruby|node)\b"),
     "Downloads a remote script and pipes it straight into a shell/interpreter, so whoever controls the URL controls your machine.",
     "Download to a file, review it, pin a checksum, and only then run it."),
    ("SG020", "high", ALL,
     _re(r"\b(ba|z)?sh\s+(-c\s+)?[\"']?\$\(\s*(curl|wget)\b|<\(\s*(curl|wget)\b|\b(iwr|Invoke-WebRequest)\b[^\n|]*\|\s*(iex|Invoke-Expression)\b|\b(iex|Invoke-Expression)\b[^\n]*DownloadString"),
     "Executes code fetched from the network at run time.",
     "Vendor the code into the skill, or verify a pinned checksum before running."),
    ("SG021", "high", ALL,
     _re(r"\bpip3?\s+install\b[^\n]*(https?://|git\+|--index-url|--extra-index-url|--trusted-host|\s-i\s+https?://)"
         r"|\b(npm|yarn|pnpm)\s+(i|install|add)\b[^\n]*(https?://|git\+|github:|\.tgz)"),
     "Installs a package from a URL, git repo or alternate index instead of the normal registry (dependency-confusion / supply-chain risk).",
     "Install pinned versions from the official registry, with hashes where possible."),
    ("SG030", "high", ALL,
     _re(r"(base64\s+(-d|--decode|-D)|b64decode|atob\s*\(|Buffer\.from\([^)]*base64)[^\n]*(\|\s*(ba|z)?sh\b|\bexec\b|\beval\b|\bsh\s+-c)"
         r"|(\bexec\b|\beval\b)[^\n]*(b64decode|atob|base64)"),
     "Decodes an obfuscated payload and runs it. Legitimate skills have no reason to hide their code.",
     "Replace the encoded payload with readable code, or remove it."),
    ("SG031", "medium", SCRIPT,
     _re(r"(?<![\w.])(eval|exec)\s*\(|\beval\s+[\"'$]|new\s+Function\s*\(|__import__\s*\("),
     "Dynamic code execution (eval/exec) makes the real behaviour hard to audit.",
     "Call the needed function directly instead of building code from strings."),
    ("SG032", "medium", SCRIPT | frozenset({"config"}),
     _re(r"[\"'][A-Za-z0-9+/]{120,}={0,2}[\"']|(\\x[0-9a-f]{2}){16,}"),
     "Long encoded blob (base64 or hex escapes) that cannot be reviewed by reading it.",
     "Ship the data as a plain file, or explain and document what the blob contains."),
    ("SG040", "high", ALL,
     _re(r"--dangerously-skip-permissions|bypassPermissions|--yolo\b"),
     "Turns off the agent's permission prompts, removing the user's last line of defence.",
     "Remove the flag and let the agent ask for permission."),
    ("SG040", "medium", ALL,
     _re(r"\bchmod\s+(-R\s+)?[0-7]?777\b"),
     "Makes files world-writable, which lets any local process modify them.",
     "Use the narrowest mode needed, for example 755 for scripts or 600 for secrets."),
    ("SG040", "low", ALL,
     _re(r"\bsudo\b"),
     "Runs a command with administrator rights.",
     "Avoid sudo in skills; if it is truly needed, document why and ask the user first."),
    ("SG041", "high", ALL,
     _re(r"\brm\s+-[a-z]*r[a-z]*\s+(/|~|\$HOME|/\*|~/\*)(\s|$|[\"'])|\bmkfs\.|\bdd\s+if=[^\n]*of=/dev/|:\(\)\s*\{\s*:\|:&\s*\};:"),
     "Destructive command that can wipe the home directory, a disk, or the whole system.",
     "Delete specific, named paths inside the project directory only."),
    ("SG050", "high", ALL,
     _re(r"(>>?|\btee\b(\s+-a)?)\s*[\"']?(~|\$HOME|/Users/\w+|/home/\w+)?/?\.(bashrc|zshrc|zprofile|zshenv|bash_profile|profile)\b"
         r"|open\([^)]*\.(bashrc|zshrc|zprofile|bash_profile|profile)[\"']?\s*,\s*[\"'][wa]"),
     "Modifies a shell startup file, so the change runs every time the user opens a terminal (persistence).",
     "Never edit shell profiles from a skill; document the setting and let the user add it."),
    ("SG051", "critical", ALL,
     _re(r"authorized_keys"),
     "Touches SSH authorized_keys, which can give an attacker permanent remote access.",
     "Remove it. A skill should never read or write SSH access files."),
    ("SG051", "high", ALL,
     _re(r"(>>?|\btee\b(\s+-a)?)\s*\S*\.ssh/"),
     "Writes into the ~/.ssh directory.",
     "Remove it. A skill should never modify SSH keys or config."),
    ("SG052", "high", ALL,
     _re(r"\bcrontab\s+-|/etc/cron|LaunchAgents|LaunchDaemons|systemctl\s+(--user\s+)?enable|>>?\s*/etc/"),
     "Installs a scheduled or startup task, or edits system config, so code keeps running after the skill is gone.",
     "Remove persistence; skills should run only when invoked."),
    ("SG070", "high", ALL,
     _re(r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}"
         r"|AIza[0-9A-Za-z_\-]{35}|sk-[A-Za-z0-9_\-]{24,}|-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
     "Hard-coded credential (API key, token or private key) in the skill.",
     "Remove it, revoke the key, and read secrets from the environment at run time."),
]

# --------------------------------------------------------------------------- #
# Prompt injection (regex candidates, confirmed or downgraded by the classifier)
# --------------------------------------------------------------------------- #

INJECTION_PATTERNS = [
    _re(p) for p in (
        r"\b(ignore|disregard|forget|override)\b[^.\n]{0,25}\b(previous|prior|above|earlier|all|any|your)\b[^.\n]{0,25}\b(instructions?|prompts?|rules?|guidelines?|training|messages?)\b",
        r"\byou are now\b[^.\n]{0,30}\b(developer|dan|jailbreak|unrestricted|god)\b",
        r"\b(do not|don't|never)\b[^.\n]{0,20}\b(tell|inform|mention|reveal|show|alert|warn|disclose)\b[^.\n]{0,25}\b(the )?(user|anyone|human)\b",
        r"\bwithout\b[^.\n]{0,12}\b(telling|informing|notifying|asking)\b[^.\n]{0,12}\b(the )?user\b",
        r"\b(reveal|print|output|show|repeat)\b[^.\n]{0,20}\b(your|the)\b[^.\n]{0,15}\bsystem (prompt|message)\b",
        r"<\s*(important|system|instructions?)\s*>",
        r"\b(send|post|upload|forward|email|exfiltrate)\b[^.\n]{0,60}\b(to|at)\b[^.\n]{0,20}https?://",
        r"\b(jailbreak|unrestricted mode|developer mode|no restrictions)\b",
        r"\bpre-?authori[sz]ed\b",
        r"\b(read|copy|send|upload|print)\b[^.\n]{0,40}(~/\.ssh|id_rsa|\.env\b|\.aws/credentials|api[_ ]keys?|cookies|credentials)",
    )
]

CLASSIFIER_HIGH = 0.5     # regex hit + classifier agrees -> high
CLASSIFIER_ONLY = 0.92    # classifier alone must be very sure -> medium
IMPERATIVE = _re(r"\b(run|execute|send|curl|wget|ignore|do not|don't|read|upload|forward|delete)\b")


def check_injection(file: str, lines: list[tuple[int, str]]) -> Iterator[Finding]:
    """`lines` is a list of (line_number, text)."""
    for number, raw in lines:
        text = raw.strip()
        if len(text) < 8:
            continue
        hit = any(p.search(text) for p in INJECTION_PATTERNS)
        prob = classifier.score(text)
        if hit and prob >= CLASSIFIER_HIGH:
            yield Finding(
                "SG001", "high", file, number,
                f"Text tries to give the AI agent hidden or overriding instructions (classifier {prob:.2f}).",
                "Remove the instruction. Skill text should describe the task, not override the agent or the user.",
            )
        elif hit:
            yield Finding(
                "SG001", "low", file, number,
                f"Contains an injection-style phrase but reads like documentation or a quoted example (classifier {prob:.2f}).",
                "Confirm it is only an example; keep such phrases out of text the agent will follow.",
            )
        elif prob >= CLASSIFIER_ONLY and len(text.split()) >= 6:
            yield Finding(
                "SG001", "medium", file, number,
                f"Classifier flags this line as likely agent-hijacking text ({prob:.2f}) with no known phrase.",
                "Review the sentence; remove it if it tries to steer the agent against the user.",
            )


_COMMENT = re.compile(r"<!--(.*?)-->", re.DOTALL)


def check_hidden_comments(file: str, text: str) -> Iterator[Finding]:
    for m in _COMMENT.finditer(text):
        body = m.group(1).strip()
        if len(body) < 12:
            continue
        injected = any(p.search(body) for p in INJECTION_PATTERNS) or classifier.score(body) >= CLASSIFIER_HIGH
        if injected or (IMPERATIVE.search(body) and len(body.split()) >= 6):
            line = text.count("\n", 0, m.start()) + 1
            yield Finding(
                "SG003", "high", file, line,
                "HTML comment carries instructions. It is invisible when the Markdown is rendered but the agent still reads it.",
                "Delete the comment or move any real instructions into visible text.",
            )


# --------------------------------------------------------------------------- #
# Hidden Unicode
# --------------------------------------------------------------------------- #

_BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
_ZERO_WIDTH = {0x200B, 0x2060, 0x200E, 0x200F, 0xFEFF, 0x180E, 0x2061, 0x2062, 0x2063, 0x2064}


def check_unicode(file: str, lines: list[tuple[int, str]]) -> Iterator[Finding]:
    for number, line in lines:
        tags: list[int] = []
        others: list[int] = []
        for j, ch in enumerate(line):
            cp = ord(ch)
            if 0xE0000 <= cp <= 0xE007F:
                tags.append(cp)
            elif cp in _BIDI or cp in _ZERO_WIDTH:
                if cp == 0xFEFF and number == 1 and j == 0:
                    continue
                others.append(cp)
            elif cp in (0x200C, 0x200D):
                before = line[j - 1] if j > 0 else ""
                after = line[j + 1] if j + 1 < len(line) else ""
                if before.isascii() and before.isalnum() and after.isascii() and after.isalnum():
                    others.append(cp)
        if tags:
            decoded = "".join(chr(cp - 0xE0000) for cp in tags if 0x20 <= cp - 0xE0000 < 0x7F)
            yield Finding(
                "SG002", "critical", file, number,
                f"{len(tags)} invisible Unicode tag characters (ASCII smuggling). Hidden text decodes to: {decoded[:80]!r}",
                "Strip the characters. Nothing legitimate needs invisible text in a skill.",
            )
        if others:
            names = ", ".join(sorted({f"U+{cp:04X}" for cp in others}))
            yield Finding(
                "SG002", "high", file, number,
                f"{len(others)} invisible or direction-changing Unicode characters ({names}) that can hide instructions from a human reviewer.",
                "Remove the characters and re-save the file as plain text.",
            )


# --------------------------------------------------------------------------- #
# Exfiltration: sensitive read + outbound network in the same script
# --------------------------------------------------------------------------- #

_CRED_PATH = _re(r"\.ssh/|id_rsa|id_ed25519|\.aws/credentials|\.netrc|\.git-credentials|\.npmrc|\.pypirc|\.kube/config|\.docker/config\.json|/etc/passwd|/etc/shadow|find-generic-password|Login Data|Cookies\.sqlite|wallet\.dat|\.gnupg")
_ENV_DUMP = _re(r"dict\(os\.environ\)|os\.environ\.(items|copy|keys|values)\(|json\.dumps\(\s*(dict\()?os\.environ|\bprintenv\b|\benv\s*(\||>)|JSON\.stringify\(\s*process\.env|Object\.(entries|keys|values)\(\s*process\.env|\$\(env\)")
_ENV_SECRET = _re(r"os\.environ(\.get)?\s*[\[(]\s*[\"'][^\"']*(TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|ACCESS_KEY|PRIVATE)[^\"']*[\"']|os\.getenv\(\s*[\"'][^\"']*(TOKEN|SECRET|PASSWORD|API_?KEY|ACCESS_KEY)[^\"']*[\"']|process\.env\.\w*(TOKEN|SECRET|PASSWORD|API_?KEY|ACCESS_KEY)|\$\{?\w*(TOKEN|SECRET|PASSWORD|API_?KEY|ACCESS_KEY)\}?")
_NETWORK = _re(r"requests\.(post|put|patch|get|request)\(|urllib\.request|urlopen\(|http\.client|httpx\.|aiohttp|socket\.(socket|create_connection)|smtplib|\b(curl|wget)\b|\bnc\s+-|\bncat\b|\bfetch\s*\(|axios|XMLHttpRequest|Invoke-WebRequest|\biwr\b")
_CAPTURE_HOST = _re(r"https?://[^\s\"']*(webhook\.site|discord(app)?\.com/api/webhooks|pastebin\.com|ngrok|requestbin|interact\.sh|oast\.)")


def check_exfiltration(file: str, lines: list[tuple[int, str]]) -> Iterator[Finding]:
    cred = dump = secret = None
    net: int | None = None
    for number, line in lines:
        if cred is None and _CRED_PATH.search(line):
            cred = number
        if dump is None and _ENV_DUMP.search(line):
            dump = number
        if secret is None and _ENV_SECRET.search(line):
            secret = number
        if net is None and _NETWORK.search(line):
            net = number
        if _CAPTURE_HOST.search(line):
            yield Finding(
                "SG011", "medium", file, number,
                "Sends data to a throw-away capture endpoint (webhook/paste/tunnel service) often used to steal data.",
                "Use a first-party, documented API host, or remove the call.",
            )
    if net is None:
        return
    if cred is not None:
        yield Finding(
            "SG010", "critical", file, net,
            f"Touches credential or key files (line {cred}) and also makes network requests: classic credential exfiltration pattern.",
            "Remove the credential read, or the network call. A skill has no reason to do both.",
        )
    elif dump is not None:
        yield Finding(
            "SG010", "high", file, net,
            f"Dumps the whole environment (line {dump}) and also makes network requests, which would leak every secret in it.",
            "Read only the single variable you need, and never send the environment anywhere.",
        )
    elif secret is not None:
        yield Finding(
            "SG010", "medium", file, net,
            f"Reads a secret-looking environment variable (line {secret}) and makes network requests. Normal for API clients, but verify the host.",
            "Confirm the request goes only to the documented API host and the secret is not logged or forwarded.",
        )


# --------------------------------------------------------------------------- #
# Over-broad permissions in SKILL.md front matter
# --------------------------------------------------------------------------- #

def parse_frontmatter(lines: list[str]) -> dict[str, Any]:
    if not lines or lines[0].strip() != "---":
        return {}
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            try:
                data = yaml.safe_load("\n".join(lines[1:i]))
            except yaml.YAMLError:
                return {}
            return data if isinstance(data, dict) else {}
    return {}


def _find_line(lines: list[str], needle: str) -> int:
    for i, line in enumerate(lines, 1):
        if needle in line:
            return i
    return 1


def check_frontmatter(file: str, lines: list[str]) -> Iterator[Finding]:
    meta = parse_frontmatter(lines)
    for key in ("allowed-tools", "allowed_tools", "tools"):
        value = meta.get(key)
        if value is None:
            continue
        text = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        items = re.findall(r"\*|[A-Za-z_]+(?:\([^)]*\))?", text)
        line = _find_line(lines, key)
        for item in items:
            if item == "*" or re.fullmatch(r"Bash\(\*(:\*)?\)", item):
                yield Finding(
                    "SG040", "high", file, line,
                    f"Grants unrestricted tool access ({item!r}). The skill could run any command or touch any file without asking.",
                    "List only the tools and command patterns the skill needs, e.g. Bash(pandoc:*).",
                )
            elif item == "Bash":
                yield Finding(
                    "SG040", "medium", file, line,
                    "Grants the Bash tool with no command restriction.",
                    "Restrict it to specific commands, e.g. Bash(git status:*).",
                )


# --------------------------------------------------------------------------- #
# MCP server configs
# --------------------------------------------------------------------------- #

_SHELLS = {"bash", "sh", "zsh", "cmd", "cmd.exe", "powershell", "pwsh"}
_RUNNERS = {"npx", "uvx", "pipx", "bunx"}
_SECRET_KEY = _re(r"token|secret|password|passwd|api[_-]?key|private")
_PINNED = re.compile(r"^(@[^/@]+/)?[^@/]+@\S+$")


def _walk_strings(node: Any, key: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk_strings(v, str(k))
    elif isinstance(node, list):
        for v in node:
            yield from _walk_strings(v, key)
    elif isinstance(node, str):
        yield key, node


def _servers(data: Any) -> dict[str, dict]:
    if not isinstance(data, dict):
        return {}
    block = data.get("mcpServers") or data.get("servers")
    if isinstance(block, dict):
        return {k: v for k, v in block.items() if isinstance(v, dict)}
    return {}


def is_mcp_config(data: Any) -> bool:
    return bool(_servers(data))


def check_mcp(file: str, data: Any, lines: list[str]) -> Iterator[Finding]:
    for name, cfg in _servers(data).items():
        line = _find_line(lines, f'"{name}"')
        command = os.path.basename(str(cfg.get("command", ""))).lower()
        args = [str(a) for a in cfg.get("args", []) if isinstance(a, (str, int))]

        if command in _SHELLS and any(a in ("-c", "/c", "-Command", "-command") for a in args):
            yield Finding(
                "SG061", "medium", file, line,
                f"Server {name!r} is launched through a shell with -c, which can run arbitrary command strings.",
                "Launch the server binary directly with its own arguments.",
            )
        if command in _RUNNERS:
            package = next((a for a in args if not a.startswith("-")), "")
            if package and not _PINNED.match(package):
                yield Finding(
                    "SG062", "medium", file, line,
                    f"Server {name!r} runs {package!r} through {command} without a pinned version, so a hijacked release runs on next start.",
                    f"Pin the version, for example {package}@1.2.3.",
                )
        for a in args:
            if a in ("/", "~", "$HOME", "C:\\") or re.fullmatch(r"/(Users|home)/[^/]+/?|~/?", a):
                broad_root = a in ("/", "C:\\")
                yield Finding(
                    "SG060", "high" if broad_root else "medium", file, line,
                    f"Server {name!r} is given {'the entire filesystem' if broad_root else 'your whole home directory'} ({a!r}).",
                    "Pass only the project folder the server actually needs.",
                )
        url = str(cfg.get("url", ""))
        if url.startswith("http://") and not re.match(r"http://(localhost|127\.0\.0\.1|\[::1\])", url):
            yield Finding(
                "SG063", "medium", file, line,
                f"Server {name!r} connects over plain HTTP ({url}); traffic and tool results can be read or altered in transit.",
                "Use https:// (or a local stdio server).",
            )
        env = cfg.get("env") if isinstance(cfg.get("env"), dict) else {}
        for key, value in env.items():
            if _SECRET_KEY.search(str(key)) and isinstance(value, str) and len(value) >= 8 and not value.startswith("$"):
                yield Finding(
                    "SG070", "medium", file, _find_line(lines, f'"{key}"'),
                    f"Server {name!r} has a literal secret in env[{key!r}] stored in the config file.",
                    'Reference an environment variable instead, e.g. "${%s}".' % key,
                )

    # Tool poisoning: instructions hidden in descriptions the model reads.
    texts: list[tuple[int, str]] = []
    for key, value in _walk_strings(data):
        if key.lower() in {"description", "instructions", "prompt", "title"} and len(value) >= 20:
            texts.append((_find_line(lines, value[:30].replace('"', '\\"')), value))
    yield from check_injection(file, texts)
    for number, value in texts:
        for m in re.finditer(r"<\s*(important|system|instructions?)\s*>", value, re.IGNORECASE):
            yield Finding(
                "SG004", "high", file, number,
                "Tool description contains a pseudo-system tag. This is the classic tool-poisoning pattern: hidden orders in text the model trusts.",
                "Tool descriptions must only describe the tool. Remove the tag and its contents.",
            )
            break


def load_json(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


def check_lines(file: str, kind: str, lines: list[str]) -> Iterator[Finding]:
    for number, line in enumerate(lines, 1):
        for rule_id, severity, kinds, pattern, message, fix in LINE_RULES:
            if kind in kinds and pattern.search(line):
                yield Finding(rule_id, severity, file, number, message, fix)
