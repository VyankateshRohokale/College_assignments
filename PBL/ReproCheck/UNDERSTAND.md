# UNDERSTAND.md: how ReproCheck works, and why it is built this way

For a second-year CS student who has to understand the project well enough to explain it and to answer "why didn't you use X?".
Function and file names below are the real ones in the code. Open the files as you read.

---

## 1. The idea in one paragraph

ReproCheck takes a research project (a folder of Python files and Jupyter notebooks), **reads it without running it**, and
reports anything that would stop a different person from getting the same results on a different computer. It turns the
findings into a 0 to 100 score and a short list of the most valuable fixes. The trick that makes this possible is Python's
built-in `ast` module, which turns source code into a tree you can walk and ask questions of ("is there a call to
`train_test_split` with no `random_state`?"), without executing any of it.

## 2. The big picture

```
 input path --> project.load() --> Project (units: files, cells, ASTs)
                                        |
        deps.read_declared() ---------> Declared (packages, pins, python version)
                                        |
        checks_code.gather() ---------> Shared (seeds, written files, aliases, downloads)
                                        |
   for each code unit:  check_unit()  +  check_notebook()      -> findings
   once per project:    check_imports(), check_project()       -> findings
                                        |
                          scanner.scan(): remove duplicates, sort
                                        |
                          ScanResult: score, rating, checklist
                                        |
                   report.py (text/json/md)   or   gui.py -> JSON -> web/app.js
```

Three ideas run through everything:

1. **Parse, never run.** Safety and speed both come from this.
2. **One finding = (rule, file, line, optional notebook cell, message, fix).** Everything else (score, checklist, GUI cards) is computed from a list of findings.
3. **Rules are data plus a small function.** The text of every rule (title, what, why, fix, severity, area) lives in one table, `RULES` in `models.py`. The GUI's "What it checks" grid and the README table are generated from that same table, so they cannot drift apart.

## 3. File-by-file tour

All code is in `src/reprocheck/`.

### `models.py` (the vocabulary)
- `Rule`: the metadata of one rule. `RULES` is a dict of all 21 (RC001 to RC099).
- `Finding`: one problem found. A *frozen dataclass* (cannot be changed after it is made). `cell` is the notebook cell number, or `None`.
- `ScanResult`: all findings plus the arithmetic:
  - `_penalties()`: points lost per rule = sum of each finding's severity cost, capped per rule (`RULE_CAP`).
  - `score` = 100 minus all penalties (never below 0). `rating` maps the score to Reproducible / Needs work / Unlikely.
  - `checklist()`: the "top fixes", sorted by points.
- Constants to know: `PENALTY = high 12, medium 6, low 2, info 0`; `RULE_CAP = 18 / 9 / 3`; thresholds 90 and 70.

### `project.py` (reading files)
- `load(target)`: if the target is a file, it is a single-file project. If it is a folder, `os.walk` visits it, skipping `.git`, `.venv`, `__pycache__` and similar, and sorts files and notes README, LICENSE, requirements, `pyproject.toml`, `environment.yml` and so on.
- `load_py` and `load_notebook` produce a `CodeUnit`: a file made of `Cell`s. A `.py` file is one cell with `index=None`. A notebook is read as plain JSON (`json.loads`) and each **code** cell becomes a `Cell` with its source and its saved `execution_count`.
- `strip_ipython()`: notebooks contain lines that are not Python, such as `%matplotlib inline` or `!pip install x`. These would make `ast.parse` fail, so each is replaced by `pass` (or `None` for `files = !ls`). The `!pip install` lines are remembered (`pip_lines`), because they count as a documented install step.
- `_parse()` returns `(tree, None)` or `(None, error)`. A file that fails to parse becomes an info finding (RC099); it never stops the scan.
- Limits: at most 5000 files, 2 MB per Python file, 10 MB per notebook.

### `deps.py` (what the project says it needs)
- `read_declared(project)` collects declarations from `requirements*.txt` (following `-r other.txt`), `pyproject.toml` (standard `[project]` and Poetry), `environment.yml` (conda, including the nested `pip:` list), `Pipfile` and `setup.py` / `setup.cfg`. It only reads text.
- `Dep.pin_state` returns `pinned` (`==`, `~=`, conda `=`, a bounded range), `lower-bound` (only `>=`) or `unpinned` (no version).
- `IMPORT_TO_DIST` maps import names to package names where they differ (`sklearn` to `scikit-learn`, `cv2` to `opencv-python`, `PIL` to `pillow`, `yaml` to `pyyaml`). `Declared.provides(name)` answers "is this import covered by something declared?".
- `STDLIB = sys.stdlib_module_names` is Python's own list of standard-library modules, so `import os` is never reported.

### `checks_code.py` (the largest file: rules that read code)
- Helpers: `dotted()` turns an `ast` node like `np.random.seed` into the string `"np.random.seed"`; `build_aliases()` records `import numpy as np` so `resolve()` can turn it into `"numpy.random.seed"`. This is how the checker recognises a function regardless of how it was imported.
- `literal_path()` rebuilds a path written as `"a/b.csv"`, `os.path.join("a","b")` or `Path("a") / "b"`.
- `gather()` makes one pass over the whole project to learn **project-wide** facts: which libraries are seeded anywhere (`SEED_FUNCS`), which files the code writes itself, and whether a unit downloads data. This is why a seed set in `utils.py` counts for `main.py`.
- `check_unit()` walks each syntax tree once and fires RC010, RC011, RC012, RC020, RC030, RC050, RC051, RC052 and RC070.
- `check_imports()` compares imports with declarations (RC001, RC002). `_guarded_import_lines()` skips imports wrapped in `try/except ImportError`.
- `_missing_data()` implements RC030, with the "stay quiet" cases: opened for writing, produced by the code, downloaded by the code, named in the README.

### `checks_notebook.py` (hidden state)
- `check_notebook()` applies RC040 to RC043 by reading the saved execution counts.
- `_ModuleNames` is an `ast.NodeVisitor` that records, for one cell, the names it **defines** at module level and the names it **reads while the cell runs**. It deliberately does not look inside function bodies (they run later). It treats comprehensions as having their own variables.
- `_use_before_define()` then flags a name read in cell N that is defined only in a later cell (RC044).

### `checks_project.py`
`check_project()` handles whole-project rules: dependency pinning (RC003), Python version (RC004), README with run steps (RC060), license (RC080).

### `scanner.py`
`scan(target)` is the only function the CLI and GUI call. It runs the loaders and checks in order, drops duplicate findings, sorts them (severity first), and returns a `ScanResult`.

### `report.py`, `cli.py`, `gui.py`, `safezip.py`
- `report.py`: `render_text`, `render_json`, `render_md`.
- `cli.py`: `argparse` with two subcommands, `scan` and `gui`. Exit codes: 0 ok, 1 below `--min-score`, 2 bad input.
- `safezip.py`: `safe_extract_zip()`, shared by the CLI and GUI (see section 6).
- `gui.py`: a small Flask app (section 6).

### `web/` (the page)
`index.html` (structure and text), `style.css` (look and animations), `app.js` (talks to the server and draws results). The "What it checks" grid and the sample buttons are filled in from `/api/rules` and `/api/samples`.

## 4. One check, in detail: RC011 (scikit-learn without `random_state`)

```python
X_train, X_test = train_test_split(X, test_size=0.2)       # <- flagged
```
1. `build_aliases()` records `train_test_split -> sklearn.model_selection.train_test_split`.
2. `check_unit()` reaches this `ast.Call`; `resolve()` gives the full name; it starts with `sklearn.`, and its last part is in `SKLEARN_RANDOM`.
3. `kw(node, "random_state")` looks for the keyword argument. It is missing (or it is `random_state=None`), so a finding is made.
4. If the call uses `**kwargs`, the checker stays quiet because it cannot see inside.
5. The finding costs 6 points (medium). A second such call costs 6 more, but the rule is capped at 9.

## 5. How the score behaves (worked example)

`samples/nearly_ok` has four findings: RC003 (a `>=` pin, low = 2), RC004 (low = 2), RC011 (medium = 6), RC052 (low = 2).
Total 12, so score 100 - 12 = **88**, "Needs work". Run it and compare. Change `random_state=0` into the call and the score becomes 94.

Why a cap per rule? Without it, a project with 40 hard-coded paths would score 0 from a single bad habit. The cap says "one kind of mistake can only hurt so much", so the score also reflects *how many different things* are wrong.

## 6. The GUI and its safety

- **Server:** `create_app()` in `gui.py` builds a Flask app with routes `/` (page), `/api/rules`, `/api/samples`, `/api/scan`.
- **Local only.** It binds to `127.0.0.1`. A `before_request` check refuses any request whose `Host` or `Origin` is not loopback. This blocks *DNS rebinding* and cross-site form posts from a malicious web page open in your browser.
- **Uploads.** Size limit 20 MB (`413` above that). Only `.zip`, `.py`, `.ipynb` accepted. Zips go through `safe_extract_zip()`, which rejects: `..` or absolute paths (**zip-slip**), symlink entries, more than 2000 entries, and more than 50 MB when unpacked (counted while copying, because a zip's header can lie about size).
- **Never executes.** Uploaded and scanned code is only parsed. There is a test that proves a file whose first line writes to disk does not.
- **Strict CSP.** The page ships `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self' ...`. So there are no inline scripts or styles, nothing is loaded from the internet, and the browser blocks any injected script.
- **No HTML injection.** `app.js` inserts scanned text with `textContent`, never `innerHTML`, so a file named `<img onerror=...>` just shows as text.
- The gauge animation sets `style.strokeDasharray` from JavaScript. Setting a style through the script's own style object is allowed by the CSP; only inline `style="..."` attributes in HTML are blocked.

## 7. Why this tech stack, and why not the others

**Python (not JavaScript, Go or Rust).** The thing being analysed is Python, and Python ships its own parser (`ast`) that is always correct for the running version. In another language we would need a Python grammar library and would risk mis-parsing newer syntax. Downside: Python is slower than Rust or Go, but scanning 298 files took about 5 seconds, which is fine for a human-triggered check.

**`ast` (not regular expressions, not `tree-sitter`/`libcst`).** Regex cannot tell a call from a comment or a string, and misses `np.random.seed` written as `from numpy.random import seed`. `ast` understands structure. `tree-sitter` and `libcst` are useful (the latter keeps comments and formatting, which matters for *rewriting* code) but are extra dependencies; we only *read*, so the standard library is enough. Downside of `ast`: it drops comments, and it fails on invalid syntax (we report that as RC099 instead of crashing).

**Static analysis (not running the code).** Running needs the right environment and data, takes time, and executes unknown code, which is a security risk and can have side effects (deleting files, calling paid APIs). Static analysis finds the problems that *prevent* a run, works on code that does not run yet, and is safe. Downside: it cannot see runtime behaviour, so it can miss problems (a seed set through a function it does not follow) and cannot prove the project works.

**Rules (not machine learning, not a language model).** The problems here are *well-defined* (a path either starts with `/Users/` or it does not). Rules are fast, local, explainable ("line 12 because..."), and give the same answer every time, which is exactly what a reproducibility tool must do. A language model would be slow, need the code sent to a service (a problem for unpublished research), vary between runs, and can invent problems. We had no labelled dataset of reproducible versus non-reproducible projects to train a model on, either. Downside: each new kind of problem needs a new hand-written rule.

**Flask (not Django, FastAPI, Streamlit or React).** We need four small routes and one HTML page. Django is far more than that. FastAPI would add async and type-schema machinery we do not use. Streamlit is quick but gives less control over the design and security headers. React would need Node, a build step and more files for a single page. Flask is small, well known, and lets us set the exact security headers. Downside: we hand-write the front end in plain JavaScript.

**A local web GUI (not a desktop app, not a hosted website).** A browser page gives a good interface with no installer. Running locally means **your unpublished code never leaves your computer**, which matters to researchers. A hosted website would require uploading code to a server (privacy and cost). Electron would add a large runtime for no gain here.

**JSON for notebooks, PyYAML and `tomllib` for configs.** A notebook is just JSON, so the standard library reads it without Jupyter installed. `tomllib` (Python 3.11+) reads `pyproject.toml`. PyYAML is the one third-party package the core needs, for `environment.yml`.

**A 0 to 100 score (not a pass/fail).** A single number is easy to track and to gate in CI (`--min-score`), but it hides detail, so we always show the findings and the fix list next to it. The weights are our judgement, written down openly.

## 8. What we would change with more time

- **Measure accuracy** on a large set of real research repositories, and tune the weights with scientists' feedback. This is the biggest gap.
- **Follow function calls** across files, so a seed set in a helper is understood properly.
- Add checks for **data versions, operating-system differences and GPU nondeterminism**.
- Support **R** and `renv`/`conda-lock` files; read `Dockerfile`.
- An **auto-fix** mode that proposes edits (for example adding `random_state=0`). This would be a good use of `libcst`.

## 9. Glossary

- **Reproducibility:** another person, on another machine, can run your code on your data and get your results.
- **Static analysis:** examining code without running it.
- **AST (abstract syntax tree):** a tree that represents the structure of code; each call, assignment and import is a node.
- **Seed:** the starting number of a pseudo-random generator. The same seed gives the same "random" numbers.
- **Pinning:** fixing an exact version (`numpy==1.26.4`) instead of "any version".
- **Hidden state (notebooks):** values left in the kernel's memory by cells run earlier or in a different order, which the file does not show.
- **Execution count:** the number in `[ ]` beside a notebook cell showing the order it was run.
- **Zip-slip:** a zip containing paths like `../../x` that escape the extraction folder when unpacked carelessly.
- **CSP (content-security policy):** a header that tells the browser which scripts and resources a page may load.
- **Heuristic:** a practical rule that usually works but is not guaranteed.
- **CI (continuous integration):** automatic checks that run when code is pushed.

## 10. Try it yourself

Run each, predict the result first, then check.

1. **See a rule fire.** In `samples/clean_study/analysis.py`, delete `random_state=SEED,` from the `train_test_split` call and run `reprocheck scan samples/clean_study`. Expect RC011 and a score of 94. Put it back.
2. **Hard-code a path.** Add `p = "/Users/you/data.csv"` to the same file. Which rule fires and how many points are lost? (RC020, medium: 6.)
3. **Break the notebook order.** Open `samples/notebook_hidden_state/ratings.ipynb`, move the `df_clean = df.dropna()` cell above the `summary` cell and set the execution counts to 1, 2, 3, 4, 5. How many findings remain? (RC003 and RC004, plus the license note.)
4. **Add a rule.** In `models.py` add `RC013` (for example "uses `os.getpid()` for a seed"), add a check in `check_unit()`, and see it appear in the GUI grid without touching the HTML.
5. **Try the cap.** Copy a file with 10 hard-coded paths and confirm the rule never takes more than 9 points.
6. **Zip it.** `zip -r p.zip samples/nearly_ok`, then drop it into the GUI Upload tab. Compare with scanning the folder. Then build a zip containing `../x.py` and confirm the GUI refuses it.
7. **Gate it.** Run `reprocheck scan samples/nearly_ok --min-score 90; echo $?`. Why is the exit code 1?
