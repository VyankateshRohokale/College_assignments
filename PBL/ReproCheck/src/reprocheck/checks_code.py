"""Checks that read Python code (scripts and notebook code cells) through the ast module.

Pure static analysis: the code is parsed, never run. Every rule here is a heuristic and is documented as such.
"""

from __future__ import annotations

import ast
import posixpath
import re
from dataclasses import dataclass, field

from .deps import STDLIB, Declared
from .models import RULES, Finding
from .project import CodeUnit, Project

# ---------------------------------------------------------------- helpers


def dotted(node: ast.AST) -> str | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def build_aliases(unit: CodeUnit) -> dict[str, str]:
    """Map local names to the module path they were imported from (np -> numpy, choice -> random.choice)."""
    aliases: dict[str, str] = {}
    for cell in unit.cells:
        if cell.tree is None:
            continue
        for node in ast.walk(cell.tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname:
                        aliases[a.asname] = a.name
                    else:
                        head = a.name.split(".")[0]
                        aliases[head] = head
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                for a in node.names:
                    if a.name != "*":
                        aliases[a.asname or a.name] = f"{node.module}.{a.name}"
    return aliases


def resolve(node: ast.AST, aliases: dict[str, str]) -> str | None:
    d = dotted(node)
    if d is None:
        return None
    head, _, rest = d.partition(".")
    base = aliases.get(head, head)
    return f"{base}.{rest}" if rest else base


def kw(call: ast.Call, name: str) -> ast.keyword | None:
    return next((k for k in call.keywords if k.arg == name), None)


def has_star_kwargs(call: ast.Call) -> bool:
    return any(k.arg is None for k in call.keywords)


def literal_path(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """A path written as a literal: 'a/b.csv', os.path.join('a','b'), Path('a')/'b'."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Call):
        name = resolve(node.func, aliases) or ""
        if name in {"os.path.join", "posixpath.join", "ntpath.join", "pathlib.Path", "pathlib.PurePath",
                    "pathlib.PosixPath", "pathlib.PurePosixPath"} and node.args:
            parts = [literal_path(a, aliases) for a in node.args]
            if all(p is not None for p in parts):
                return posixpath.join(*[p.replace("\\", "/") for p in parts])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = literal_path(node.left, aliases), literal_path(node.right, aliases)
        if left is not None and right is not None:
            return posixpath.join(left.replace("\\", "/"), right.replace("\\", "/"))
    return None


def parent_map(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def make(rule_id: str, unit: CodeUnit, cell_index: int | None, line: int, message: str) -> Finding:
    r = RULES[rule_id]
    return Finding(rule_id, r.severity, unit.path, line, message, r.fix, cell_index)


# ---------------------------------------------------------------- tables

SEED_ALL = {"random", "numpy", "torch", "tensorflow"}
SEED_FUNCS: dict[str, set[str]] = {
    "random.seed": {"random"},
    "numpy.random.seed": {"numpy"},
    "torch.manual_seed": {"torch"},
    "torch.random.manual_seed": {"torch"},
    "torch.cuda.manual_seed": {"torch"},
    "torch.cuda.manual_seed_all": {"torch"},
    "tensorflow.random.set_seed": {"tensorflow"},
    "tensorflow.set_random_seed": {"tensorflow"},
    "tensorflow.compat.v1.set_random_seed": {"tensorflow"},
    "tensorflow.keras.utils.set_random_seed": SEED_ALL,
    "keras.utils.set_random_seed": SEED_ALL,
    "transformers.set_seed": SEED_ALL,
    "accelerate.utils.set_seed": SEED_ALL,
    "pytorch_lightning.seed_everything": SEED_ALL,
    "lightning.seed_everything": SEED_ALL,
    "lightning.pytorch.seed_everything": SEED_ALL,
}
SEEDED_NUMPY_CTORS = {"numpy.random.default_rng", "numpy.random.RandomState", "numpy.random.Generator",
                      "numpy.random.PCG64", "numpy.random.MT19937", "numpy.random.SeedSequence",
                      "numpy.random.Philox", "numpy.random.SFC64"}
CLOCK_CALLS = {"time.time", "time.time_ns", "time.perf_counter", "datetime.datetime.now", "datetime.datetime.utcnow",
               "datetime.now", "os.getpid", "datetime.datetime.today"}

NUMPY_NON_DRAWS = {"seed", "default_rng", "RandomState", "Generator", "SeedSequence", "PCG64", "MT19937",
                   "Philox", "SFC64", "get_state", "set_state", "BitGenerator"}
RANDOM_NON_DRAWS = {"seed", "Random", "SystemRandom", "getstate", "setstate"}
TORCH_DRAWS = {"torch.rand", "torch.randn", "torch.randint", "torch.randperm", "torch.rand_like",
               "torch.randn_like", "torch.randint_like", "torch.normal", "torch.bernoulli", "torch.multinomial"}

SKLEARN_RANDOM = {
    "train_test_split", "ShuffleSplit", "StratifiedShuffleSplit", "GroupShuffleSplit", "RepeatedKFold",
    "RepeatedStratifiedKFold", "RandomForestClassifier", "RandomForestRegressor", "ExtraTreesClassifier",
    "ExtraTreesRegressor", "GradientBoostingClassifier", "GradientBoostingRegressor",
    "HistGradientBoostingClassifier", "HistGradientBoostingRegressor", "AdaBoostClassifier", "AdaBoostRegressor",
    "BaggingClassifier", "BaggingRegressor", "DecisionTreeClassifier", "DecisionTreeRegressor", "KMeans",
    "MiniBatchKMeans", "GaussianMixture", "MLPClassifier", "MLPRegressor", "SGDClassifier", "SGDRegressor",
    "TSNE", "make_classification", "make_regression", "make_blobs", "make_moons", "make_circles", "resample",
    "shuffle", "RandomizedSearchCV", "IsolationForest", "NMF", "FastICA", "TruncatedSVD", "Perceptron",
}
SKLEARN_SHUFFLE_ONLY = {"KFold", "StratifiedKFold", "GroupKFold", "StratifiedGroupKFold"}

READ_FUNCS = {
    "open", "builtins.open", "io.open", "pandas.read_csv", "pandas.read_excel", "pandas.read_json",
    "pandas.read_parquet", "pandas.read_table", "pandas.read_pickle", "pandas.read_feather", "pandas.read_hdf",
    "pandas.read_stata", "pandas.read_fwf", "pandas.read_sas", "pandas.read_spss", "pandas.read_xml",
    "numpy.load", "numpy.loadtxt", "numpy.genfromtxt", "numpy.fromfile", "torch.load", "cv2.imread",
    "PIL.Image.open", "scipy.io.loadmat", "librosa.load", "soundfile.read", "geopandas.read_file", "h5py.File",
    "joblib.load", "xarray.open_dataset", "imageio.imread", "imageio.v2.imread", "skimage.io.imread",
    "matplotlib.pyplot.imread", "nibabel.load", "netCDF4.Dataset", "polars.read_csv", "polars.read_parquet",
}
WRITE_ATTRS = {"to_csv", "to_json", "to_parquet", "to_pickle", "to_excel", "to_feather", "to_hdf", "savefig",
               "save", "savez", "savez_compressed", "savetxt", "to_file", "to_numpy", "write_csv"}
WRITE_FUNCS = {"numpy.save", "numpy.savez", "numpy.savez_compressed", "numpy.savetxt", "matplotlib.pyplot.savefig",
               "joblib.dump", "cv2.imwrite", "imageio.imwrite"}
DOWNLOAD_FUNCS = {"urllib.request.urlretrieve", "urllib.request.urlopen", "requests.get", "wget.download",
                  "gdown.download", "gdown.download_folder", "datasets.load_dataset", "kaggle.api.dataset_download_files",
                  "torchvision.datasets", "sklearn.datasets.fetch_openml", "sklearn.datasets.fetch_20newsgroups",
                  "sklearn.datasets.fetch_california_housing", "tensorflow.keras.datasets", "huggingface_hub.hf_hub_download",
                  "huggingface_hub.snapshot_download", "pooch.retrieve", "wget"}
DOWNLOAD_SHELL = re.compile(r"\b(wget|curl|gdown|kaggle|unzip|git\s+clone|dvc\s+pull|aws\s+s3|gsutil)\b", re.I)

CLOCK_NOW = {"datetime.datetime.now", "datetime.datetime.today", "datetime.datetime.utcnow", "datetime.date.today",
             "pandas.Timestamp.now", "pandas.Timestamp.today", "pandas.to_datetime.now"}
LISTING_FUNCS = {"os.listdir", "glob.glob", "glob.iglob", "os.scandir", "os.walk"}
LISTING_ATTRS = {"glob", "rglob", "iterdir"}

ABS_PATH = re.compile(r"^(/Users/[^/\s]+|/home/[^/\s]+|/root/|[A-Za-z]:[\\/]|/mnt/[a-z]/|/content/drive|/kaggle/|/Volumes/)")
SECRET_NAME = re.compile(r"(api[_-]?key|secret|token|passw(?:or)?d|passwd|access[_-]?key|private[_-]?key|auth[_-]?key)", re.I)
SECRET_VALUE = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
PLACEHOLDER = re.compile(r"(your|example|changeme|placeholder|dummy|xxx|<.*>|\.\.\.|\$\{|\{\{|none|null|todo|insert|replace|enter)", re.I)


@dataclass
class Shared:
    """Facts gathered across the whole project before any finding is made."""
    seeded: set[str] = field(default_factory=set)               # libraries seeded somewhere in the project
    produced: set[str] = field(default_factory=set)             # file basenames the code itself writes
    aliases: dict[str, dict[str, str]] = field(default_factory=dict)
    downloads: dict[str, bool] = field(default_factory=dict)    # unit path -> fetches data itself
    local_modules: set[str] = field(default_factory=set)


def gather(project: Project) -> Shared:
    sh = Shared()
    for rel in project.all_files:
        parts = rel.split("/")
        sh.local_modules.update(parts[:-1])
        if rel.endswith(".py"):
            sh.local_modules.add(parts[-1][:-3])
    for unit in project.units:
        sh.local_modules.add(unit.path.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        al = build_aliases(unit)
        sh.aliases[unit.path] = al
        downloads = any(DOWNLOAD_SHELL.search(line) for line in unit.shell_lines)
        for cell in unit.cells:
            if cell.tree is None:
                continue
            for node in ast.walk(cell.tree):
                if not isinstance(node, ast.Call):
                    continue
                name = resolve(node.func, al) or ""
                if name in SEED_FUNCS:
                    sh.seeded |= SEED_FUNCS[name]
                elif name in SEEDED_NUMPY_CTORS and node.args and not _is_none(node.args[0]):
                    sh.seeded.add("numpy")
                if name in DOWNLOAD_FUNCS or any(name.startswith(d + ".") for d in DOWNLOAD_FUNCS):
                    downloads = True
                if name in {"os.system", "subprocess.run", "subprocess.call", "subprocess.check_call"} and node.args:
                    arg = node.args[0]
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and DOWNLOAD_SHELL.search(arg.value):
                        downloads = True
                _record_writes(node, name, al, sh)
        sh.downloads[unit.path] = downloads
    return sh


def _is_none(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _open_mode(call: ast.Call) -> str:
    mode = call.args[1] if len(call.args) > 1 else (kw(call, "mode").value if kw(call, "mode") else None)
    return mode.value if isinstance(mode, ast.Constant) and isinstance(mode.value, str) else "r"


def _record_writes(node: ast.Call, name: str, al: dict[str, str], sh: Shared) -> None:
    target = None
    if name in {"open", "builtins.open", "io.open"} and node.args and set(_open_mode(node)) & set("wax+"):
        target = node.args[0]
    elif name in WRITE_FUNCS and node.args:
        target = node.args[0] if name != "torch.save" else None
    elif name == "torch.save" and len(node.args) > 1:
        target = node.args[1]
    elif isinstance(node.func, ast.Attribute) and node.func.attr in WRITE_ATTRS and node.args:
        target = node.args[0]
    if target is not None:
        p = literal_path(target, al)
        if p:
            sh.produced.add(posixpath.basename(p.replace("\\", "/")))


# ---------------------------------------------------------------- the per-unit checks


def check_unit(unit: CodeUnit, project: Project, declared: Declared, sh: Shared) -> list[Finding]:
    out: list[Finding] = []
    al = sh.aliases.get(unit.path, {})
    readme = project.readme_text.lower()
    used_lib: dict[str, tuple[int | None, int, int]] = {}      # lib -> (cell, first line, count)
    unseeded_ctor: list[tuple[int | None, int]] = []
    clock_hits: list[tuple[int | None, int]] = []
    imports_sklearn = any(v.startswith("sklearn") for v in al.values())

    for cell in unit.cells:
        tree = cell.tree
        if tree is None:
            continue
        parents = parent_map(tree)
        docstrings = {id(n.value) for n in ast.walk(tree)
                      if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
        for node in ast.walk(tree):
            # ---- hard-coded paths, credentials in string constants
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                s = node.value
                if ABS_PATH.match(s) and len(s) < 300:
                    out.append(make("RC020", unit, cell.index, node.lineno,
                                    f"The path {s[:80]!r} only exists on the author's machine."))
                for pat in SECRET_VALUE:
                    if pat.search(s):
                        out.append(make("RC070", unit, cell.index, node.lineno,
                                        "A string here looks like a real key or token "
                                        f"({_mask(pat.search(s).group(0))})."))
                        break
            # ---- credentials assigned to a suspicious name
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for t in node.targets:
                    nm = t.id if isinstance(t, ast.Name) else (t.attr if isinstance(t, ast.Attribute) else None)
                    if nm and _secret_like(nm, node.value.value):
                        out.append(make("RC070", unit, cell.index, node.lineno,
                                        f"`{nm}` is set to a literal value ({_mask(node.value.value)})."))
            if isinstance(node, ast.keyword) and node.arg and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str) and _secret_like(node.arg, node.value.value):
                out.append(make("RC070", unit, cell.index, node.value.lineno,
                                f"The argument `{node.arg}` is given a literal value ({_mask(node.value.value)})."))
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) and isinstance(v, ast.Constant) \
                            and isinstance(v.value, str) and _secret_like(k.value, v.value):
                        out.append(make("RC070", unit, cell.index, v.lineno,
                                        f"The entry {k.value!r} holds a literal value ({_mask(v.value)})."))

            # ---- set iteration
            if isinstance(node, (ast.For, ast.AsyncFor)):
                if _is_set_expr(node.iter, al):
                    out.append(make("RC051", unit, cell.index, node.lineno, "This loop runs over a set."))
            if isinstance(node, ast.comprehension) and _is_set_expr(node.iter, al):
                out.append(make("RC051", unit, cell.index, node.iter.lineno, "This comprehension runs over a set."))

            if not isinstance(node, ast.Call):
                continue
            name = resolve(node.func, al) or ""

            # ---- list(set(...)) / tuple(set(...))
            if name in {"list", "tuple"} and node.args and _is_set_expr(node.args[0], al) \
                    and not _inside_sorted(node, parents, al):
                out.append(make("RC051", unit, cell.index, node.lineno, f"{name}(set(...)) gives an unpredictable order."))

            # ---- seeding from the clock
            if name in SEED_FUNCS or name in SEEDED_NUMPY_CTORS:
                for arg in list(node.args) + [k.value for k in node.keywords]:
                    for sub in ast.walk(arg):
                        if isinstance(sub, ast.Call) and (resolve(sub.func, al) or "") in CLOCK_CALLS:
                            out.append(make("RC012", unit, cell.index, node.lineno,
                                            f"{name}(...) is seeded from the clock."))
                            break
                    else:
                        continue
                    break

            # ---- randomness without a seed (usage; judged against project-wide seeds later)
            lib = _random_lib(name, node)
            if lib:
                prev = used_lib.get(lib)
                used_lib[lib] = (prev[0], prev[1], prev[2] + 1) if prev else (cell.index, node.lineno, 1)
            if name in SEEDED_NUMPY_CTORS and name in {"numpy.random.default_rng", "numpy.random.RandomState"} \
                    and (not node.args or _is_none(node.args[0])) and not any(k.arg == "seed" for k in node.keywords):
                unseeded_ctor.append((cell.index, node.lineno))

            # ---- scikit-learn without random_state
            if imports_sklearn and name.startswith("sklearn."):
                short = name.rsplit(".", 1)[-1]
                flagged = False
                if short in SKLEARN_RANDOM:
                    flagged = True
                elif short in SKLEARN_SHUFFLE_ONLY:
                    sh_kw = kw(node, "shuffle")
                    flagged = bool(sh_kw and isinstance(sh_kw.value, ast.Constant) and sh_kw.value.value is True)
                if flagged and not has_star_kwargs(node):
                    rs = kw(node, "random_state")
                    if rs is None:
                        out.append(make("RC011", unit, cell.index, node.lineno, f"{short}(...) is called without random_state."))
                    elif _is_none(rs.value):
                        out.append(make("RC011", unit, cell.index, node.lineno, f"{short}(...) is called with random_state=None."))

            # ---- clock
            if name in CLOCK_NOW or name == "datetime.now" or name == "datetime.today":
                clock_hits.append((cell.index, node.lineno))

            # ---- directory listings
            listing = name in LISTING_FUNCS or (isinstance(node.func, ast.Attribute) and node.func.attr in LISTING_ATTRS
                                                and name not in LISTING_FUNCS)
            if listing and not _inside_sorted(node, parents, al):
                shown = name if name in LISTING_FUNCS else f".{node.func.attr}()"
                out.append(make("RC052", unit, cell.index, node.lineno, f"{shown} returns files in an arbitrary order."))

            # ---- data files that are not in the project
            if name in READ_FUNCS and node.args or (name in READ_FUNCS and _path_kw(node)):
                out.extend(_missing_data(node, name, unit, cell.index, project, declared, sh, al, readme))

    # ---- seeds: report once per library per unit
    for lib, (cidx, line, n) in used_lib.items():
        if lib not in sh.seeded:
            label = {"random": "Python's random module", "numpy": "NumPy random numbers",
                     "torch": "PyTorch random numbers", "tensorflow": "TensorFlow random numbers"}[lib]
            extra = f" ({n} calls)" if n > 1 else ""
            out.append(make("RC010", unit, cidx, line, f"{label} are drawn{extra} but no seed for them is set anywhere in the project."))
    for cidx, line in unseeded_ctor:
        out.append(make("RC010", unit, cidx, line, "A random generator is created without a seed."))
    if clock_hits:
        cidx, line = clock_hits[0]
        more = f" and {len(clock_hits) - 1} more place(s)" if len(clock_hits) > 1 else ""
        out.append(make("RC050", unit, cidx, line, f"The current date/time is read here{more}, so results can depend on when it runs."))
    return out


def _mask(value: str) -> str:
    return value[:4] + "..." if len(value) > 4 else "..."


def _secret_like(name: str, value: str) -> bool:
    return bool(SECRET_NAME.search(name)) and len(value) >= 8 and not PLACEHOLDER.search(value) \
        and not re.fullmatch(r"[A-Z_]{4,}", value) and " " not in value.strip()


def _is_set_expr(node: ast.AST, al: dict[str, str]) -> bool:
    if isinstance(node, (ast.Set, ast.SetComp)):
        return True
    return isinstance(node, ast.Call) and (resolve(node.func, al) or "") in {"set", "frozenset"}


def _inside_sorted(node: ast.AST, parents: dict[ast.AST, ast.AST], al: dict[str, str], hops: int = 3) -> bool:
    cur = node
    for _ in range(hops):
        cur = parents.get(cur)
        if cur is None or isinstance(cur, ast.stmt):
            return False
        if isinstance(cur, ast.Call) and (resolve(cur.func, al) or "") == "sorted":
            return True
    return False


def _random_lib(name: str, call: ast.Call) -> str | None:
    if name.startswith("random."):
        return None if name.split(".", 1)[1] in RANDOM_NON_DRAWS else "random"
    if name.startswith("numpy.random."):
        return None if name.rsplit(".", 1)[-1] in NUMPY_NON_DRAWS else "numpy"
    if name in TORCH_DRAWS or name.startswith("torch.nn.init."):
        return "torch"
    if name == "torch.utils.data.DataLoader":
        s = kw(call, "shuffle")
        return "torch" if s and isinstance(s.value, ast.Constant) and s.value.value is True else None
    if name.startswith("tensorflow.random.") and name.rsplit(".", 1)[-1] not in {"set_seed", "Generator"}:
        return "tensorflow"
    return None


def _path_kw(call: ast.Call) -> bool:
    return any(k.arg in {"filepath_or_buffer", "path", "filename", "file", "fname", "fp"} for k in call.keywords)


def _missing_data(node: ast.Call, name: str, unit: CodeUnit, cidx: int | None, project: Project, declared: Declared,
                  sh: Shared, al: dict[str, str], readme: str) -> list[Finding]:
    if project.single_file or not project.all_files:
        return []                         # existence of data files can only be judged for a whole project
    arg = node.args[0] if node.args else next(k.value for k in node.keywords
                                              if k.arg in {"filepath_or_buffer", "path", "filename", "file", "fname", "fp"})
    path = literal_path(arg, al)
    if not path or "://" in path or any(c in path for c in "*?[]{}%") or ABS_PATH.match(path) or path.startswith(("/", "~")):
        return []
    path = path.replace("\\", "/")
    base = posixpath.basename(path)
    if "." not in base:
        return []
    if name in {"open", "builtins.open", "io.open", "h5py.File", "netCDF4.Dataset"} and set(_open_mode(node)) & set("wax+"):
        return []
    if base in sh.produced or sh.downloads.get(unit.path):
        return []
    if base.lower() in readme or path.lower() in readme:
        return []
    unit_dir = posixpath.dirname(unit.path)
    for cand in (posixpath.normpath(path), posixpath.normpath(posixpath.join(unit_dir, path))):
        if not cand.startswith("..") and cand in project.all_files:
            return []
    return [make("RC030", unit, cidx, node.lineno,
                 f"{name.rsplit('.', 1)[-1]}({path!r}) reads a file that is not in the project, "
                 "and nothing in the code or README creates or downloads it.")]


# ---------------------------------------------------------------- imports (project level)


def check_imports(project: Project, declared: Declared, sh: Shared) -> list[Finding]:
    """RC001 / RC002: third-party imports versus the declared dependencies."""
    if project.single_file:
        return []
    first_seen: dict[str, tuple[CodeUnit, int | None, int]] = {}
    for unit in project.units:
        for cell in unit.cells:
            if cell.tree is None:
                continue
            guarded = _guarded_import_lines(cell.tree)
            for node in ast.walk(cell.tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module.split(".")[0]]
                for top in names:
                    if top in STDLIB or top in sh.local_modules or top in {"__future__", "get_ipython"}:
                        continue
                    if node.lineno in guarded:
                        continue
                    first_seen.setdefault(top, (unit, cell.index, node.lineno))
    if not first_seen:
        return []
    out: list[Finding] = []
    has_decl = bool(declared.deps or declared.sources)
    if not has_decl:
        listed = ", ".join(sorted(first_seen)[:8]) + (" ..." if len(first_seen) > 8 else "")
        unit, cidx, line = next(iter(first_seen.values()))
        # one project-level finding, anchored at the first import
        out.append(make("RC002", unit, cidx, line,
                        f"The project imports {len(first_seen)} third-party package(s) ({listed}) but has no "
                        "requirements.txt, pyproject.toml or environment.yml."))
        return out
    for top, (unit, cidx, line) in sorted(first_seen.items()):
        if top.lower() in {"ipython", "ipykernel"} or declared.provides(top):
            continue
        out.append(make("RC001", unit, cidx, line,
                        f"`{top}` is imported but no matching package is declared in {', '.join(declared.sources) or 'the dependency files'}."))
    return out


def _guarded_import_lines(tree: ast.AST) -> set[int]:
    """Lines of imports inside try/except ImportError: optional dependencies, not required ones."""
    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            catches = False
            for h in node.handlers:
                types = [h.type] if h.type is not None else []
                if isinstance(h.type, ast.Tuple):
                    types = list(h.type.elts)
                for t in types:
                    if getattr(t, "id", "") in {"ImportError", "ModuleNotFoundError", "Exception"}:
                        catches = True
            if catches:
                for sub in node.body:
                    for n in ast.walk(sub):
                        if isinstance(n, (ast.Import, ast.ImportFrom)):
                            lines.add(n.lineno)
    return lines
