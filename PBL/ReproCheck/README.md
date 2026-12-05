# ReproCheck

**Will your research code run on someone else's computer?**

ReproCheck reads a Python research project (scripts and Jupyter notebooks) and lists what would stop another person
reproducing your results: missing or unpinned packages, random numbers with no seed, file paths that only exist on one
laptop, data files that are not in the project, notebooks run in a secret order, and more. It gives a 0 to 100
reproducibility score, the fixes that matter most first, and the exact line for every problem.

It is a **static** checker: it reads your code like a proofreader and **never runs it**. Everything stays on your computer.

Project by Vyankatesh Rohokale, Bhoomi Rai and Shreyanshi Singh (Group 18), Symbiosis Institute of Technology, Pune.
PBL 1, AY 2026-27.

---

## Quickstart (3 commands)

You need Python 3.11 or newer.

```
cd ReproCheck
./run.sh
# the GUI opens at http://127.0.0.1:8765
```

`run.sh` creates a virtual environment, installs what it needs the first time, and starts the web GUI.
To see the checker work without the browser: `./run_demo.sh`.

Windows: use `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -e ".[gui]"`, then `reprocheck gui`.

---

## Using the GUI

1. **Give it a project.** Type a folder path, or drop a `.zip`, a `.py` script or a `.ipynb` notebook on the Upload tab.
   Or click one of the four **sample projects** to try it straight away.
2. **Read the result.** The gauge shows the score, the **Top fixes** list shows what to fix first (with the points you
   win back), and every finding names the file, line (and notebook cell) with a plain-language reason and a fix.
3. **Filter and export.** Search the findings, filter by area, and export the report as JSON or Markdown.

Give it a **folder** for the full check. A single `.py` or `.ipynb` file skips the project-level checks (dependencies,
README, license, data files) because it cannot see the rest of the project.

## Using the command line

```
reprocheck scan <folder | file.py | notebook.ipynb | project.zip> [--format text|json|md] [--min-score N]
reprocheck gui  [--port 8765] [--no-browser]
```

| Exit code | Meaning |
|---|---|
| 0 | Scan finished (and the score is at least `--min-score`, if you gave one) |
| 1 | The score is below `--min-score` (use it as a gate in CI) |
| 2 | Bad input: path not found, unreadable zip, port in use |

Example CI step: `reprocheck scan . --min-score 80`.

---

## What it checks

| ID | Severity | Area | What it looks for |
|---|---|---|---|
| RC001 | high | Environment | Code imports a package that your requirements file does not list. |
| RC002 | high | Environment | The project uses third-party packages but declares none. |
| RC003 | medium | Environment | A package has no version, or only a minimum version (>=). |
| RC004 | low | Environment | Nothing says which Python version the project was built for. |
| RC010 | medium | Randomness | Code draws random numbers (random, NumPy, PyTorch, TensorFlow) but never sets a seed. |
| RC011 | medium | Randomness | A scikit-learn splitter, model or generator is used without random_state. |
| RC012 | medium | Randomness | A seed is computed from the current time. |
| RC020 | medium | Data | A path like /Users/<name>/..., C:\... or /content/drive/... is written into the code. |
| RC030 | high | Data | Code reads a file that is not in the project and no step creates or downloads it. |
| RC040 | medium | Notebooks | Every code cell has no execution count: the notebook was saved without being run. |
| RC041 | high | Notebooks | Cells were executed in a different order from how they appear in the file. |
| RC042 | medium | Notebooks | Some code cells were executed and others were not. |
| RC043 | low | Notebooks | Execution counts skip numbers (for example 1, 2, 5). |
| RC044 | high | Notebooks | A cell uses a variable that is only defined in a later cell. |
| RC050 | low | Randomness | Code calls datetime.now(), today() or similar. |
| RC051 | low | Randomness | A loop or list() runs over a set. |
| RC052 | low | Randomness | os.listdir, glob or iterdir results are used without sorted(). |
| RC060 | medium | Project | There is no README, or it never says how to install or run the project. |
| RC070 | high | Safety | A password, token or API key is typed directly into a file. |
| RC080 | info | Project | The project has no LICENSE file. |
| RC099 | info | Project | A file or notebook cell could not be parsed, so it was skipped. |

**Score.** Start at 100. Each finding takes off points by severity: high 12, medium 6, low 2, info 0. One rule can never
take off more than 18 (high), 9 (medium) or 3 (low), so a single repeated mistake cannot sink a project.
**90 to 100 = Reproducible. 70 to 89 = Needs work. Below 70 = Unlikely to reproduce.**

---

## Sample projects (in `samples/`)

| Sample | Expected score | What it shows |
|---|---|---|
| `clean_study` | **100** Reproducible | Pinned requirements, seeds set, relative paths, data included, README with steps, license |
| `nearly_ok` | **88** Needs work | One `>=` pin, no Python version, `train_test_split` without `random_state`, unsorted `os.listdir` |
| `notebook_hidden_state` | **66** Unlikely | Cells run out of order, a variable used before its definition, one cell never run, loose pin |
| `messy_lab` | **23** Unlikely | No dependency file, hard-coded paths, missing data, unseeded randomness, a credential in the code, no README |

These numbers are checked by the test suite, so they stay true as the code changes.

## Tests

```
.venv/bin/python -m pytest -q        # 67 tests
```

They cover every rule (a positive and a negative case each), scoring, the CLI exit codes, and the GUI: security headers,
loopback-only access, uploads, zip-slip, symlink and zip-bomb rejection, and that uploaded code is never executed.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ReproCheck needs Python 3.11 or newer` | Install Python 3.11+, then `PYTHON=/path/to/python3.12 ./run.sh` |
| `cannot start the GUI on port 8765` | Another program uses that port. Run `./run.sh --port 8800` |
| The page does not open by itself | Open `http://127.0.0.1:8765` yourself (use the port you chose) |
| "no such path" in the GUI | Type the full path, for example `/Users/you/research/project`. `~` also works |
| Score looks too harsh or too kind | It is a heuristic. Read each finding; see the limits below |
| Sample chips are missing | They only appear when you run from the source folder (the `samples/` directory) |
| `permission denied: ./run.sh` | `chmod +x run.sh run_demo.sh` |

## Limits (please read)

- **Static check only.** It reads code but never runs it, so it cannot prove a project runs.
- **Python only** (scripts and `.ipynb`). R, MATLAB and Julia code is not understood.
- It **cannot judge whether your science is correct**, only whether others could rerun it.
- Heuristics can **miss** problems (for example a seed set in a helper function it cannot follow) and sometimes **flag**
  harmless code (for example a `glob` result that you sort later in another line). Treat findings as prompts to look.
- Import names are matched to package names with a built-in table of common cases (`sklearn` to `scikit-learn`,
  `cv2` to `opencv-python`, and so on). An unusual package can be reported as undeclared by mistake.
- Notebook "use before define" checks follow cell order and ignore function bodies, so they can miss problems that
  appear only when a function is called.
