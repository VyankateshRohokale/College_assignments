# ReproCheck: explaining it to the panel

A guide to present and defend the project. Read it with `UNDERSTAND.md` (how the code works) open beside it.

---

## 1. The problem in one minute

Research code is often shared, but frequently **cannot be rerun by anyone else**. The usual reasons are small and boring:

- a package is used but never listed, or listed without a version, and a newer release behaves differently;
- a file path like `/Users/jane/thesis/data.csv` exists only on the author's laptop;
- the data file is not in the project at all;
- random numbers are drawn without a seed, so every run gives different results;
- a Jupyter notebook only works because its cells were run in an order the file does not show (hidden state);
- there is no README saying how to start.

Reproducibility is a core requirement of science, and it is checked **late and by hand**: a reader tries to run the code and it fails.
**ReproCheck moves that check to before you share.** It reads the project and tells the author exactly what would break.

**Who it is for:** students, lab researchers and anyone publishing analysis code in Python or Jupyter, especially scientists
who are not software engineers.

## 2. What we built

- A **checker** (`reprocheck scan`) with **20 rules** in six areas (Environment, Randomness, Data, Notebooks, Project, Safety),
  plus one "file could not be read" notice.
- A **0 to 100 reproducibility score**, a rating, and a **Top fixes** list ordered by how many points each fix wins back.
- A **local web GUI** (Flask) and a **command line** with exit codes for use as a CI gate.
- Four **sample projects** with known scores, and a **67-test** suite.
- It **never executes** the project. It only parses code (Python's `ast` module) and reads notebooks as JSON.

## 3. Architecture

```
  folder / .py / .ipynb / .zip
              |
              v
   +----------------------+   zip? -> safezip.py (no zip-slip, symlinks, bombs)
   |  project.py  load()  |   walks files, skips .venv/.git, reads notebooks as JSON,
   +----------+-----------+   strips %magics, parses every code cell with ast
              |
              v
   +----------------------+        +--------------------------------+
   |  deps.py             |        |  checks_code.py   gather()     |
   |  read_declared()     |        |  seeds, written files, aliases |
   |  requirements,       |        +---------------+----------------+
   |  pyproject, env.yml, |                        |
   |  Pipfile, setup.py   |                        v
   +----------+-----------+        +--------------------------------+
              |                    |  checks_code.check_unit()      |  RC010 RC011 RC012 RC020 RC030
              |                    |  checks_notebook.check_nb()    |  RC040-RC044
              |                    |  checks_code.check_imports()   |  RC001 RC002
              +------------------->|  checks_project.check_project()|  RC003 RC004 RC060 RC080
                                   +---------------+----------------+
                                                   |  findings
                                                   v
                                   +--------------------------------+
                                   | scanner.py: dedupe, sort       |
                                   | models.py : score, rating,     |
                                   |             top-fixes checklist|
                                   +---------------+----------------+
                                                   |
                         +-------------------------+----------------------+
                         v                                                v
                  report.py (text / json / md)                 gui.py (Flask, 127.0.0.1 only)
                         |                                                |
                       cli.py                                   web/ (index.html, style.css, app.js)
```

## 4. One scan, traced: `samples/messy_lab`

`reprocheck scan samples/messy_lab` (two files: `analysis.py`, `plots.py`).

1. **Load.** `project.load()` walks the folder, finds the two `.py` files, parses each with `ast`. No README, no requirements.
2. **Declared dependencies.** `deps.read_declared()` finds nothing: no `requirements.txt`, `pyproject.toml` or `environment.yml`.
3. **Gather.** `checks_code.gather()` collects project-wide facts: no seed call anywhere; which file names the code writes itself.
4. **Per-file checks** (`check_unit`) walk the syntax tree and fire:
   - `analysis.py:11` `API_KEY = "a8f3..."` -> **RC070** credential (the value is shown masked, never in full);
   - `analysis.py:13` and `plots.py:5` absolute paths -> **RC020**;
   - `analysis.py:14` reads `data/raw/patients_v2.csv`, which is not in the project -> **RC030**;
   - `analysis.py:16-17` `np.random.normal`, `random.sample` with no seed anywhere -> **RC010** twice;
   - `analysis.py:21-22` `train_test_split` and `RandomForestClassifier` without `random_state` -> **RC011** twice;
   - `analysis.py:25` `for group in set(...)` -> **RC051**; `:28` `os.listdir` unsorted -> **RC052**; `:29` `datetime.now()` -> **RC050**.
5. **Imports.** Six third-party packages are imported and nothing declares them -> one **RC002** (not six separate "undeclared" errors).
6. **Project checks.** No README -> **RC060**; no Python version -> **RC004**; no LICENSE -> **RC080** (info).
7. **Score.** 15 findings. Points lost: RC002 12, RC030 12, RC070 12, RC010 9 (capped), RC011 9 (capped), RC020 9 (capped),
   RC060 6, RC004 2, RC050 2, RC051 2, RC052 2, RC080 0 = 77. **Score 100 - 77 = 23, "Unlikely to reproduce".**
8. **Top fixes.** Sorted by points: dependency file (+12), data file (+12), credential (+12), then the capped rules (+9 each).

## 5. How the hardest checks work (plain words)

- **Notebook hidden state.** A notebook file stores an *execution count* for each cell (the `[3]` next to a cell).
  If the counts are not 1, 2, 3 down the page, the cells were run in a different order from how they read. ReproCheck compares the counts
  (RC041 out of order, RC042 some never run, RC043 gaps, RC040 never run).
- **Use before define (RC044).** For every code cell it lists the names the cell *defines* and the names it *reads* while it executes,
  then flags a name read in cell N that is defined only in a later cell. Names inside function bodies are ignored, because
  a function body runs later.
- **Undeclared imports (RC001).** It collects every `import` that is not standard library and not a module of the project itself,
  and compares against the declared packages, using a small table for names that differ (`sklearn` is the package `scikit-learn`).
  Imports inside `try/except ImportError` are treated as optional and skipped.
- **Missing data files (RC030).** For calls such as `pd.read_csv("data/x.csv")` or `open("x.txt")` with a literal path, it checks the path
  against the files actually in the project. It stays quiet if the file is opened for writing, produced by the code, downloaded
  by the code, or named in the README.
- **Seeds (RC010/RC011).** It looks for random calls (`random`, `numpy.random`, PyTorch, TensorFlow) and for seed calls anywhere in the project, and for
  scikit-learn functions called without `random_state`.

## 6. Honest limits (say these before the panel finds them)

- **Static only.** It cannot prove the project runs, and it does not run it. A clean report means "no problems we know how to find".
- **Python and Jupyter only.** No R, MATLAB or Julia.
- **Cannot judge the science.** A reproducible wrong answer still scores 100.
- **Heuristics.** It can miss things (a seed set inside a helper function it cannot follow) and flag harmless code.
- **Package-name table.** Matching imports to packages uses a built-in list of common cases. A rare package can be reported as undeclared.
- **Our own evidence is small.** We tested on 4 hand-made sample projects, 67 unit tests, and a run over 298 files of a large open-source
  codebase for speed (about 5 seconds). We have **not** measured accuracy on a large set of real research repositories. That is the main
  next step.

## 7. How it compares with existing tools

| Tool | What it does (in short) | How ReproCheck differs |
|---|---|---|
| **nbval** | A pytest plugin that re-runs a notebook and compares each cell's output with the saved one. | nbval *executes* the notebook (needs the environment to already work). ReproCheck reads the notebook without running it and explains *why* it may not rerun. |
| **repo2docker / Binder** | Builds a container image from a repository's configuration files so it can be launched, for example on mybinder.org. | They build an environment from what you declared; they do not tell you what you forgot to declare. ReproCheck checks the declarations. |
| **ReproZip** | Records a run of an experiment (system calls) and packs the files and libraries it used into a bundle for rerunning elsewhere. | ReproZip needs a successful run first. ReproCheck works before any run, on code that may not run yet. |
| **pip-check** | Shows installed packages and which have newer versions available. | It is about outdated installs, not about whether a project is reproducible. |
| **pipreqs / deptry** | Static tools that read imports to generate a requirements file (pipreqs) or find missing and unused dependencies (deptry). | Closest in spirit to our import check. ReproCheck adds the rest: seeds, paths, data files, notebook order, README, credentials, and a single score. |

These tools are complementary. A good workflow would be: run ReproCheck, fix the findings, then use repo2docker or Binder to share it.

## 8. The multidisciplinary angle (proposed, not confirmed)

The users of ReproCheck are mostly **scientists who write code but are not software engineers**. The natural partner is a
life-science or other science department, whose researchers can:

- supply **real analysis scripts and notebooks** (with permission) to test the checker on genuine research code, not only our hand-made samples;
- tell us which findings are **useful and which are noise**, so we can tune the rules.

**Status: this collaboration is proposed and not yet confirmed.** No department has agreed, and we will not claim one until it does.
The first step would be to ask a Life Sciences or Biotechnology faculty member at SIU for three small real scripts to try it on.

## 9. Ten questions the panel may ask

1. **Why static analysis and not just run the code?**
   Running needs a working environment, the data, and time, and it executes unknown code, which is a security risk. The point is to catch the problems that *stop* a run. Static analysis also works on code that does not run yet.
2. **How accurate is it?**
   We have not measured it on a large real-world set. On our four samples and 67 tests it behaves as specified. It is heuristic: it can miss problems and sometimes flags harmless code. We say so in the GUI and README.
3. **How is the score decided? Is it arbitrary?**
   It is a transparent formula: 100 minus points per finding (high 12, medium 6, low 2), with a cap per rule so one repeated mistake cannot sink a project. The weights are our judgement and are written in the README. We would calibrate them against real projects in future work.
4. **Why not use an AI language model to review the code?**
   A model would be slow, would need the code sent to a service (a privacy problem for unpublished research), could give different answers each time (the opposite of reproducible), and could invent problems. Rules are fast, local, explainable and repeatable.
5. **Isn't `pip freeze` enough?**
   It records what is installed on one machine, including packages the project never uses, and says nothing about seeds, paths, data files or notebook order. It also is not run if the author forgets.
6. **What stops a malicious project from harming the user?**
   The code is only parsed, never executed (tested). Uploaded zips are extracted with checks for path escapes, symlinks, too many files and too much data. The GUI listens on `127.0.0.1` only and refuses other hosts and origins, and ships a strict content-security policy.
7. **What did you build yourselves and what did you use?**
   We wrote the checker, the rules, the notebook analysis, the scoring and the GUI. We used Python's standard library (`ast`, `json`, `tomllib`), PyYAML to read `environment.yml`, and Flask for the local web server.
8. **Does it work for R or MATLAB?**
   No. Python and Jupyter notebooks only. Adding a language means writing a new reader and rules for it.
9. **What is the real-world use?**
   A researcher runs it before submitting code with a paper, or a lab adds `reprocheck scan . --min-score 80` to its automated checks. A student can use it before handing in a project.
10. **What would you do next?**
    Measure it on a set of real research repositories, tune the rules with scientists' feedback, add checks for data versions and operating-system differences, and consider R support.

## 10. Three-minute demo script

| Time | Do | Say |
|---|---|---|
| 0:00 | Open the GUI home page. | "Research code is shared all the time, but often cannot be rerun. ReproCheck checks that before you share." |
| 0:25 | Point to the hero card and the 'How it works' strip. | "Give it a project, it reads the code without running it, and gives a score and a fix list." |
| 0:45 | Click **Clean study**. | "A good project scores 100: pinned packages, seeds, relative paths, data included, a README." |
| 1:05 | Click **Messy lab code**. Let the gauge animate. | "Typical lab code scores 23. The Top fixes list shows what to do first, and how many points each wins back." |
| 1:35 | Open two findings: the hard-coded path and the credential. | "Each finding gives the exact line, why it matters and the fix. Note the key is masked, never repeated back." |
| 1:55 | Click **Notebook with hidden state**. | "Here cell 3 ran as number 1 and uses a variable defined later. It only works with hidden kernel state." |
| 2:20 | Open the Upload tab, drop `nearly_ok.zip`. | "You can drop a zip. It scores 88: one loose version and a few unseeded splits." |
| 2:40 | Mention the terminal. | "The same checker runs on the command line with exit codes, so a lab can use it as a gate." |
| 2:50 | Show the limits note. | "It is static and heuristic. We say plainly what it cannot do. Next step is testing on real lab code." |

## 11. Quick facts to remember

- **20 rules** (plus one notice) in 6 areas. **Score:** 100 minus points; 90+ Reproducible, 70-89 Needs work, under 70 Unlikely.
- Samples: **100, 88, 66, 23**. Tests: **67**. Speed: about **300 files in 5 seconds**.
- Python 3.11+, standard library `ast`, PyYAML, Flask. Nothing leaves the computer.
