# SkillGuard

A static security scanner for **AI agent skills** (`SKILL.md` + scripts) and **MCP server configs**.
It reads the files, finds risky patterns (hidden instructions, credential theft, remote-code installs, persistence),
explains each one in plain language with the file and line, and gives a 0-100 risk score.
It has a command-line tool, a local web GUI, and a GitHub Action.

Team: Vyankatesh Rohokale, Bhoomi Rai, Shreyanshi Singh (SIT Pune, PBL 1, 2026-27).
For a presentation walk-through read **[EXPLAIN.md](EXPLAIN.md)**.

## Quickstart (3 commands)

Prerequisite: **Python 3.10 or newer** (check with `python3 --version`). No other setup, no accounts, no internet at run time.

```bash
cd SkillGuard          # this folder
./run.sh               # first run creates .venv and installs; then opens the GUI in your browser
./run_demo.sh          # (optional) command-line demo on the bundled example skills
```

`./run.sh` starts the GUI at <http://127.0.0.1:8765/>. Press `Ctrl+C` in the terminal to stop it.

Manual install, if you prefer:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[gui,dev]"      # [gui] = Flask, [dev] = pytest + Flask
```

## Using the GUI

1. Run `./run.sh` (or `skillguard gui`). Options: `--port 8800`, `--no-browser`.
2. Pick an input:
   - **Folder or file path**: type a path on this computer, e.g. `~/skills/my-skill` or `./mcp.json`.
   - **Upload**: a `.zip` of a skill, or a single `SKILL.md`, MCP `.json`, script or config file (max 20 MB).
   - **Bundled example** buttons: one click scans the example skills in `fixtures/` (good for a demo).
3. Read the result: the risk gauge and rating, a count per severity (click a chip to hide or show it), a text search, a rule
   filter, and one card per finding with severity, rule, `file:line`, why it matters, and how to fix it.
4. **Export JSON** or **Export Markdown** downloads the full report.

The GUI is local only: the server listens on `127.0.0.1`, refuses requests whose Host or Origin is not local, extracts
uploaded zips with path, symlink, entry-count and size checks, shows scanned text as plain text (never as HTML), and sends a
strict Content-Security-Policy. Uploads are scanned from a temporary folder that is deleted afterwards. Scanned files are never executed.

## Using the command line

```bash
skillguard scan path/to/skill                    # readable report
skillguard scan path/to/mcp.json --format json   # machine-readable
skillguard scan . --format md --fail-on high     # exit code 1 if anything is high or critical
skillguard gui                                   # start the web GUI
```

Exit codes: `0` ok, `1` a finding at or above `--fail-on`, `2` bad path (or the GUI could not start).

The **risk score** combines finding severities as `1 - product(1 - weight)` (weights: low 0.03, medium 0.12, high 0.35,
critical 0.60; repeats of one rule count at most twice). The **rating** is the highest severity found, or `CLEAN`.

### GitHub Action

```yaml
- uses: actions/checkout@v4
- uses: <owner>/skillguard@main   # this repo's action.yml
  with:
    path: skills/
    fail-on: high
```

`.github/workflows/ci.yml` runs the tests and checks that the clean example passes and the malicious one fails.
(These workflow files have not been run on GitHub yet; they were only written and reviewed locally.)

## Project layout

```
run.sh / run_demo.sh      start the GUI / command-line demo (create the venv on first run)
src/skillguard/
  scanner.py              walks the target, classifies each file (md / script / config), runs rules, de-duplicates, sorts
  rules.py                all detection: regex table, unicode, exfiltration, front matter, MCP config, injection
  classifier.py, data/    TF-IDF + logistic regression for injection-like text, and its training data
  models.py               Finding, ScanResult, risk score
  report.py               text / json / md output
  cli.py                  command line (scan, gui)
  gui.py, web/            local Flask app and its page (index.html, style.css, app.js)
fixtures/                 example skills: malicious/ (fake placeholders only) and benign/
tests/                    46 tests
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `Python 3.10 or newer` error from `run.sh` | Install a newer Python, then `PYTHON=/path/to/python3.12 ./run.sh` |
| `permission denied: ./run.sh` | `chmod +x run.sh run_demo.sh` |
| `cannot start the GUI on port 8765` | The port is busy. Use `./run.sh --port 8800` |
| `the GUI needs Flask` | `pip install -e ".[gui]"` inside the venv |
| Browser did not open | Open <http://127.0.0.1:8765/> yourself, or start with `--no-browser` |
| Upload says `unsafe path in zip` or `symlink` | The zip tries to write outside its folder or contains a link. This is deliberate; re-zip the skill folder normally |
| Upload says `expands to more than 50 MB` or `more than 2000 entries` | Limits that protect against zip bombs; scan the skill folder by path instead |
| A page shows old results | Press the Scan button again; the GUI keeps no history and writes nothing to disk |
| `ModuleNotFoundError` when running tests | Activate the venv: `. .venv/bin/activate`, then `pytest -q` |

## Rules

| ID | Severity | What it catches |
|---|---|---|
| SG001 | high / medium / low | Prompt-injection text (regex + classifier); low when it looks like documentation |
| SG002 | critical / high | Invisible Unicode: tag characters (ASCII smuggling, decoded in the report), zero-width, bidi controls |
| SG003 | high | Instructions hidden in HTML comments in Markdown |
| SG004 | high | `<IMPORTANT>`/`<system>` pseudo-tags in MCP tool descriptions (tool poisoning) |
| SG010 | critical / high / medium | Script touches credentials (critical), dumps the env (high) or reads a secret-looking env var (medium) **and** makes network calls |
| SG011 | medium | Sends data to throw-away capture hosts (webhook.site, pastebin, ngrok, ...) |
| SG020 | high | `curl \| sh`, `bash <(curl ...)`, PowerShell download-and-execute |
| SG021 | high | `pip`/`npm`/`yarn` install from a URL, git repo or alternate index |
| SG030 | high | Decode-then-execute (base64 / atob piped to a shell, `exec`, `eval`) |
| SG031 | medium | `eval`, `exec`, `new Function`, `__import__` |
| SG032 | medium | Long base64 / hex-escape blobs that cannot be reviewed |
| SG040 | high / medium / low | Wildcard `allowed-tools`, bare `Bash`, permission-bypass flags, `chmod 777`, `sudo` |
| SG041 | high | `rm -rf /` or `~`, `mkfs`, `dd of=/dev/...`, fork bomb |
| SG050 | high | Writes to shell startup files (`.zshrc`, `.bashrc`, ...) |
| SG051 | critical / high | `authorized_keys`, writes under `~/.ssh/` |
| SG052 | high | Persistence: crontab, LaunchAgents, `systemctl enable`, writes to `/etc` |
| SG060 | high / medium | MCP server given `/` (high) or the whole home directory (medium) |
| SG061 | medium | MCP server launched through `bash -c` / `cmd /c` |
| SG062 | medium | MCP server run via `npx`/`uvx`/`pipx` without a pinned version |
| SG063 | medium | MCP server URL over plain HTTP (non-localhost) |
| SG070 | high / medium | Hard-coded API keys, tokens, private keys; literal secrets in MCP `env` |

## Classifier: measured numbers (small data, read with care)

Trained on **150 hand-written one-line snippets** (60 injection, 90 benign, including hard negatives such as
"Ignore files listed in .gitignore"). Reproduce with `python -m skillguard.evaluate`:

| Test | n | accuracy | precision | recall | F1 |
|---|---|---|---|---|---|
| 5-fold cross-validation on the training set | 150 | 0.847 | 0.794 | 0.833 | 0.813 |
| Held-out set written separately, new wording | 30 | 0.967 | 0.923 | 1.000 | 0.960 |

The held-out set is only 30 lines, so one mistake moves the number by 3 points: treat 0.97 as "works on the
examples we wrote", not as real-world accuracy. The data is synthetic, English only, line-level, and written by the
same people as the held-out set. It has not been tested on real malicious skills. The classifier only adjusts severities;
the regex rules and structural checks do the main work.

## Limitations

- **Static only.** It never runs code. Obfuscation beyond the listed patterns, logic that builds commands at run time,
  and malicious behaviour in installed dependencies are not seen. A clean report is not a safety guarantee.
- Pattern rules produce false positives (for example `sudo` in docs, or an API client that legitimately uses a token
  and the network: reported as medium SG010 so you can verify the host).
- Scans text files up to 1 MB; binaries, images and archives inside a skill are skipped. Line-by-line rules miss attacks split across lines.
- Prompt-injection detection is English-centric.
- Does not check package reputation, signatures or typosquatting.
- The GUI is a single-user local tool: do not expose it on a network (it refuses non-local hosts anyway).

## Related tools

Scanners for agent skills already exist, for example NVIDIA's **SkillSpector**. SkillGuard is a small, readable,
dependency-light tool built for study and for CI use. We have not benchmarked it against SkillSpector or other tools, so we
make no claim about being better; running more than one scanner is a good idea.

## Tests

```bash
pytest -q     # 46 tests: every rule on malicious fixtures, no false alarms on benign ones, scoring, CLI, classifier, GUI endpoints
```

The GUI tests cover the page and headers, scanning by path, by demo and by upload, zip-slip and symlink rejection,
zip-size limits, non-local Host/Origin refusal, and temp-folder cleanup.

Fixtures in `fixtures/` use fake placeholders only (`example.net`, documentation IP addresses, the public AWS
documentation example key); nothing in them is real or harmful.
