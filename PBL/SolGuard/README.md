# SolGuard

An ML-assisted vulnerability scanner for Solidity smart contracts, with a command line and a local
web interface. It reads `.sol` files with its own lightweight parser (no `solc`, no Docker, no
internet at run time), flags 10 common bug classes with a line number, a plain-language explanation
and a patched code snippet, and uses a small scikit-learn model to say how likely each flagged
function is to be genuinely vulnerable.

**Team:** Vyankatesh Rohokale, Bhoomi Rai, Shreyanshi Singh (PBL 1, Group 18).

> Looking for the presentation notes? See [EXPLAIN.md](EXPLAIN.md).

## What you need

- Python **3.10 or newer** (`python3 --version`). Tested on 3.13.
- About 300 MB of disk for the virtual environment (scikit-learn and NumPy).
- Internet **only for the first install** of the dependencies. After that everything is offline.
- macOS or Linux for `run.sh`. On Windows use the manual steps below.

## Quickstart (3 commands)

```bash
cd ~/Desktop/college_assignments/PBL/SolGuard     # 1. go to the project
./run.sh                                          # 2. first run: creates .venv, installs, opens the GUI
# 3. press Ctrl+C in the terminal when you are done
```

`./run.sh` starts the GUI at <http://127.0.0.1:8765> and opens it in your browser. The next runs
skip the installation and start in about a second.

Want a terminal-only demo instead? `./run_demo.sh` scans every bundled sample and prints the results.

### Manual install (same thing, step by step, also for Windows)

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
solguard gui                          # or: python -m solguard gui
```

## Using the GUI

1. **Pick a contract.** Use the *Sample contract* dropdown (10 vulnerable and 4 safe examples), click
   *Upload .sol file*, or paste your own code into the editor.
2. **Press Scan** (or `Ctrl/Cmd + Enter`). *ML ranking* adds a likelihood percentage to each finding;
   untick it to see the rule-based result only.
3. **Read the result.** Vulnerable lines are highlighted in the source, coloured by severity
   (red high, orange medium, blue low). Each card on the right shows the severity, rule ID,
   location, **Why** it is a problem, the **Fix**, the ML likelihood and *Show patched code*.
4. **Navigate.** Click a card to jump to its line, or click a highlighted line to jump to its card.
   Click the severity chips ("1 high", "2 medium") to hide or show a severity.
5. **Export.** *Export JSON* or *Export Markdown* downloads the report for the code currently
   in the editor.
6. *Edit source* switches back to the editor so you can fix the code and scan again.

The GUI listens on `127.0.0.1` only, so other computers on your network cannot reach it. It rejects
requests that do not address `localhost`, accepts JSON only, limits input to 256 KB and stores nothing.

```bash
solguard gui --port 9000        # use another port
solguard gui --no-browser       # do not open a tab automatically
```

## Using the command line

```bash
solguard scan samples/vulnerable/EtherBank.sol          # text report
solguard scan contracts/ --format json                  # a whole directory, JSON
solguard scan contracts/ --format md -o report.md       # Markdown report to a file
solguard scan contracts/ --fail-on high                 # exit code 1 if any high finding (for CI)
solguard scan contracts/ --confirmed-only               # hide findings the ML model rates unlikely
solguard scan contracts/ --slither                      # cross-check with Slither if it is installed
solguard evaluate                                       # cross-validated precision / recall of the ML layer
solguard detectors                                      # list the 10 detectors
python -m solguard scan ...                             # same CLI without the installed script
```

`scan` options: `--format text|json|md`, `--min-severity info|low|medium|high`, `--fail-on LEVEL`,
`--no-ml`, `--confirmed-only`, `--no-snippets`, `--slither`, `-o FILE`.
Exit codes: `0` ok, `1` a finding at `--fail-on` severity or above, `2` bad path or no `.sol` files.

Example output for `samples/vulnerable/EtherBank.sol`:

```
[HIGH] SG001 Reentrancy
  samples/vulnerable/EtherBank.sol:17  (EtherBank.withdraw)
  withdraw() makes a low-level call (line 17) and only afterwards updates balances (line 19). ...
  Fix: Follow checks-effects-interactions: update the state first, make the external call last.
  ML: 72% likely vulnerable (likely)
  Suggested code:
    |     function withdraw(uint256 amount) external {
    |         require(balances[msg.sender] >= amount, "insufficient balance");
    |         balances[msg.sender] -= amount; // too late: receiver already re-entered
    |         (bool sent, ) = msg.sender.call{value: amount}("");
    |         require(sent, "transfer failed");
    |     }
```

(The comment on the moved line is carried over from the original source. The fix moves the balance update above the call.)

## Detectors

| ID | Detects | Severity | Rule of thumb |
|---|---|---|---|
| SG001 | Reentrancy | high | a low-level `.call` is followed, in the same function, by a write to contract state; skipped with `nonReentrant`-style modifiers or a manual lock variable |
| SG002 | `tx.origin` authorization | high / medium | `tx.origin` compared in `require`/`if`; `tx.origin == msg.sender` is ignored |
| SG003 | Unchecked low-level call | medium | `.call/.send/.delegatecall/.staticcall` as a bare statement, or its success flag captured but never read |
| SG004 | Delegatecall to user-controlled target | high | target is a parameter, `msg.sender`, or a variable that a public unprotected function can set |
| SG005 | Unprotected `selfdestruct` | high | reachable from a public function with no owner/role check |
| SG006 | Missing access control | high / medium | public function with no check that writes an owner/admin/implementation variable, sends `address(this).balance`, or mints |
| SG007 | Integer overflow/underflow | medium / low | pragma allows only Solidity < 0.8 (medium) or also < 0.8 (low), no SafeMath, arithmetic not range-checked by an earlier `require`/`if` |
| SG008 | Timestamp dependence | medium / low | `block.timestamp`/`now` used for randomness or equality (medium) or in a comparison (low) |
| SG009 | Floating or missing pragma | low | `^`, `>=`, ranges, or no pragma |
| SG010 | Unbounded loop | high / medium | loop bounded by a growing storage array; high if it makes external calls |

Every finding has: `id`, `title`, `severity`, `file`, `line`, `contract`, `function`, `description`,
`fix`, `snippet` and (function-level findings) `ml_score` and `ml_verdict`.

## Tests

```bash
.venv/bin/python -m pytest        # 100 tests, about 6 seconds
```

They cover the lexer and parser, a positive and a negative case for every detector, all 10 vulnerable
and 4 safe sample contracts (exact expected finding IDs; safe ones must scan clean), patched-snippet
generation, the ML dataset and loose cross-validation floors, every CLI format and exit code, the
Slither mapping (fixture JSON), and the GUI endpoints (scan, export, samples, input validation,
size limit, localhost-only guard).

## Project layout

```
run.sh, run_demo.sh   one-command GUI launcher and terminal demo
solguard/             lexer, parser, analysis, detectors, fixes, features, dataset, ml, scanner, report, cli
solguard/gui/         Flask app (app.py) and the web page (static/index.html, app.css, app.js)
samples/              vulnerable/ (10 contracts), safe/ (4 contracts)
examples/             samples_report.md, evaluation.json
tests/                pytest suite
EXPLAIN.md            presentation notes: architecture, walk-through, numbers, panel Q&A, demo script
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `python3: command not found` or the version is too old | Install Python 3.10+ from python.org, then `PYTHON=python3.12 ./run.sh` to pick a specific one. |
| `Permission denied: ./run.sh` | `chmod +x run.sh run_demo.sh` or run `bash run.sh`. |
| `cannot start on port 8765` | Something else uses the port. Run `./run.sh --port 9000`. |
| The browser did not open | Open <http://127.0.0.1:8765> yourself (use the port you chose). |
| `pip install` fails or hangs | The first install needs internet. Check the connection, then delete the `.venv` folder and run `./run.sh` again. |
| `the GUI needs Flask` | `source .venv/bin/activate && pip install flask` (or `pip install -e .`). |
| `No module named solguard` | Activate the environment (`source .venv/bin/activate`) or use `./run.sh`. |
| The sample dropdown says "Samples unavailable" | Start the GUI from the project folder with an editable install (`pip install -e .`), because the samples live next to the code. |
| `no .sol files found` | The path you gave has no `.sol` files; pass a file or a folder that contains them. |
| `--slither` prints "Slither is not installed" | Expected. Slither is optional; install it separately if you want the cross-check. |
| A scan shows "No findings" | That is not proof the code is safe. SolGuard checks 10 patterns heuristically. |

## Limitations

SolGuard is a heuristic first-pass scanner, not a substitute for an audit. It has no type system,
data-flow or symbolic execution, so it misses bugs and sometimes flags safe code. Reentrancy covers only
low-level `.call` followed by a state write in the same function. Imports are not followed. The ML
layer is trained on a small hand-written dataset and has not been benchmarked on real-world
contracts. The full list, with the measured numbers, is in [EXPLAIN.md](EXPLAIN.md).
