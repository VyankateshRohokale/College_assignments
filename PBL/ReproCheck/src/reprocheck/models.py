"""Data model: findings, rule metadata, the 0-100 reproducibility score and the fix checklist."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

SEVERITIES = ("info", "low", "medium", "high")
RANK = {name: i for i, name in enumerate(SEVERITIES)}

# Points taken off the score per finding, and the most one rule may take off in total.
PENALTY = {"info": 0, "low": 2, "medium": 6, "high": 12}
RULE_CAP = {"info": 0, "low": 3, "medium": 9, "high": 18}      # 1.5 findings' worth, so one rule cannot sink a project

RATING_GOOD = 90   # score >= 90  -> "Reproducible"
RATING_OK = 70     # score >= 70  -> "Needs work", otherwise "Unlikely to reproduce"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    severity: str
    title: str          # short name shown in the GUI grid and the checklist
    what: str           # one plain-language sentence: what the rule looks for
    why: str            # why it breaks reproducibility
    fix: str            # imperative one-liner used in the "top fixes" checklist
    family: str         # grouping for the GUI: Environment, Randomness, Data, Notebooks, Project, Safety


RULES: dict[str, Rule] = {r.rule_id: r for r in [
    Rule("RC001", "high", "Import not declared",
         "Code imports a package that your requirements file does not list.",
         "Someone installing from your requirements will hit ModuleNotFoundError.",
         "Add every imported third-party package to requirements.txt (or pyproject / environment.yml).",
         "Environment"),
    Rule("RC002", "high", "No dependency file",
         "The project uses third-party packages but declares none.",
         "Nobody can tell which packages, or which versions, to install.",
         "Add a requirements.txt (pip freeze > requirements.txt) or an environment.yml.",
         "Environment"),
    Rule("RC003", "medium", "Dependency not pinned",
         "A package has no version, or only a minimum version (>=).",
         "A newer release can change results or break the code months later.",
         "Pin exact versions with == (or ~=) for every dependency.",
         "Environment"),
    Rule("RC004", "low", "Python version not stated",
         "Nothing says which Python version the project was built for.",
         "Behaviour and package availability differ between Python versions.",
         "State the Python version (.python-version, requires-python, environment.yml, or the README).",
         "Environment"),
    Rule("RC010", "medium", "Randomness without a seed",
         "Code draws random numbers (random, NumPy, PyTorch, TensorFlow) but never sets a seed.",
         "Every run gives different numbers, so results cannot be matched exactly.",
         "Set a seed once at the top (random.seed, np.random.seed or default_rng(seed), torch.manual_seed ...).",
         "Randomness"),
    Rule("RC011", "medium", "scikit-learn without random_state",
         "A scikit-learn splitter, model or generator is used without random_state.",
         "Train/test splits and model weights change on every run.",
         "Pass random_state=<number> to train_test_split, KFold(shuffle=True), and every random model.",
         "Randomness"),
    Rule("RC012", "medium", "Seed taken from the clock",
         "A seed is computed from the current time.",
         "The 'seed' changes every run, which defeats its purpose.",
         "Use a fixed number as the seed and record it.",
         "Randomness"),
    Rule("RC020", "medium", "Hard-coded absolute path",
         "A path like /Users/<name>/..., C:\\... or /content/drive/... is written into the code.",
         "It only exists on the author's machine.",
         "Use paths relative to the project (pathlib, os.path.join) or a documented config variable.",
         "Data"),
    Rule("RC030", "high", "Data file not in the project",
         "Code reads a file that is not in the project and no step creates or downloads it.",
         "The script fails immediately on any other machine.",
         "Include the file (or a small sample), generate it in the pipeline, or document the download step.",
         "Data"),
    Rule("RC040", "medium", "Notebook never run",
         "Every code cell has no execution count: the notebook was saved without being run.",
         "Nothing proves the notebook actually works from top to bottom.",
         "Restart the kernel, Run All, and save the notebook.",
         "Notebooks"),
    Rule("RC041", "high", "Cells run out of order",
         "Cells were executed in a different order from how they appear in the file.",
         "The saved results come from a hidden order the file does not show.",
         "Restart the kernel and Run All so the cells execute top to bottom, then save.",
         "Notebooks"),
    Rule("RC042", "medium", "Some cells never run",
         "Some code cells were executed and others were not.",
         "Skipped cells leave variables undefined or stale.",
         "Run every cell in order (Restart and Run All) or delete cells you do not need.",
         "Notebooks"),
    Rule("RC043", "low", "Gaps in execution numbers",
         "Execution counts skip numbers (for example 1, 2, 5).",
         "Cells were deleted or re-run, so the saved output may not match the code.",
         "Restart the kernel and Run All to get clean, consecutive numbers.",
         "Notebooks"),
    Rule("RC044", "high", "Variable used before it is defined",
         "A cell uses a variable that is only defined in a later cell.",
         "It works only because of hidden kernel state; running top to bottom fails.",
         "Move the definition above its first use, then Restart and Run All.",
         "Notebooks"),
    Rule("RC050", "low", "Depends on the current date or time",
         "Code calls datetime.now(), today() or similar.",
         "The output can differ depending on when you run it.",
         "Pass dates as parameters or fixed values instead of reading the clock.",
         "Randomness"),
    Rule("RC051", "low", "Iterates over a set",
         "A loop or list() runs over a set.",
         "Set order for strings changes between runs (hash randomisation).",
         "Use sorted(...) around the set before looping.",
         "Randomness"),
    Rule("RC052", "low", "Unsorted file listing",
         "os.listdir, glob or iterdir results are used without sorted().",
         "File order differs between operating systems and file systems.",
         "Wrap the listing in sorted(...).",
         "Randomness"),
    Rule("RC060", "medium", "No README or no run steps",
         "There is no README, or it never says how to install or run the project.",
         "A reader cannot tell where to start.",
         "Add a README with install and run commands (for example pip install -r requirements.txt, python main.py).",
         "Project"),
    Rule("RC070", "high", "Credential written in the code",
         "A password, token or API key is typed directly into a file.",
         "It is a security leak and ties the code to one person's account.",
         "Remove it, rotate the key, and read it from an environment variable instead.",
         "Safety"),
    Rule("RC080", "info", "No license file",
         "The project has no LICENSE file.",
         "Others are not clearly allowed to reuse or build on the work.",
         "Add a LICENSE file (MIT, Apache-2.0, CC-BY ...).",
         "Project"),
    Rule("RC099", "info", "File could not be read",
         "A file or notebook cell could not be parsed, so it was skipped.",
         "Problems inside it are not reported.",
         "Fix the syntax error or check the file is valid Python.",
         "Project"),
]}


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    file: str
    line: int
    message: str
    fix: str
    cell: int | None = None     # 1-based notebook cell number, None for plain files

    @property
    def title(self) -> str:
        return RULES[self.rule_id].title

    def to_dict(self) -> dict:
        d = asdict(self)
        d["title"] = self.title
        return d


@dataclass
class ChecklistItem:
    rule_id: str
    title: str
    count: int
    points: int
    fix: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScanResult:
    target: str
    files_scanned: int
    findings: list[Finding]
    single_file: bool = False
    notes: list[str] = field(default_factory=list)

    def _penalties(self) -> dict[str, int]:
        """Points lost per rule: each finding costs its own severity's penalty, capped per rule."""
        total: dict[str, int] = {}
        worst: dict[str, str] = {}
        for f in self.findings:
            total[f.rule_id] = total.get(f.rule_id, 0) + PENALTY[f.severity]
            if f.rule_id not in worst or RANK[f.severity] > RANK[worst[f.rule_id]]:
                worst[f.rule_id] = f.severity
        return {rid: min(RULE_CAP[worst[rid]], pts) for rid, pts in total.items()}

    @property
    def score(self) -> int:
        return max(0, 100 - sum(self._penalties().values()))

    @property
    def rating(self) -> str:
        s = self.score
        if s >= RATING_GOOD:
            return "Reproducible"
        if s >= RATING_OK:
            return "Needs work"
        return "Unlikely to reproduce"

    def checklist(self, limit: int = 6) -> list[ChecklistItem]:
        pen = self._penalties()
        counts: dict[str, int] = {}
        for f in self.findings:
            counts[f.rule_id] = counts.get(f.rule_id, 0) + 1
        items = [ChecklistItem(rid, RULES[rid].title, counts[rid], pts, RULES[rid].fix)
                 for rid, pts in pen.items() if pts > 0]
        items.sort(key=lambda i: (-i.points, i.rule_id))
        return items[:limit]

    def to_dict(self) -> dict:
        counts = {s: 0 for s in SEVERITIES}
        for f in self.findings:
            counts[f.severity] += 1
        return {
            "target": self.target,
            "score": self.score,
            "rating": self.rating,
            "files_scanned": self.files_scanned,
            "single_file": self.single_file,
            "counts": counts,
            "notes": self.notes,
            "checklist": [c.to_dict() for c in self.checklist()],
            "findings": [f.to_dict() for f in self.findings],
        }
