"""Read the project's dependency declarations (requirements, pyproject, environment.yml, Pipfile, setup.py).

Only reads text. Never installs or imports anything.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .project import Project

STDLIB = set(sys.stdlib_module_names)

# import name -> distribution names that provide it (normalised). Only names that differ from the import.
IMPORT_TO_DIST: dict[str, set[str]] = {
    "sklearn": {"scikit-learn", "sklearn"},
    "cv2": {"opencv-python", "opencv-python-headless", "opencv-contrib-python", "opencv"},
    "pil": {"pillow", "pil"},
    "yaml": {"pyyaml"},
    "bs4": {"beautifulsoup4", "bs4"},
    "skimage": {"scikit-image"},
    "bio": {"biopython"},
    "dateutil": {"python-dateutil"},
    "dotenv": {"python-dotenv"},
    "jwt": {"pyjwt"},
    "serial": {"pyserial"},
    "attr": {"attrs"},
    "tensorflow": {"tensorflow", "tensorflow-cpu", "tensorflow-gpu", "tensorflow-macos", "tf-nightly"},
    "torch": {"torch", "pytorch"},
    "torchvision": {"torchvision"},
    "mpl_toolkits": {"matplotlib"},
    "pylab": {"matplotlib"},
    "umap": {"umap-learn"},
    "levenshtein": {"levenshtein", "python-levenshtein"},
    "zmq": {"pyzmq"},
    "openssl": {"pyopenssl"},
    "docx": {"python-docx"},
    "fitz": {"pymupdf"},
    "nacl": {"pynacl"},
    "magic": {"python-magic"},
    "git": {"gitpython"},
    "markdown": {"markdown"},
    "psycopg2": {"psycopg2", "psycopg2-binary"},
    "mysqldb": {"mysqlclient"},
    "usb": {"pyusb"},
    "wx": {"wxpython"},
    "gi": {"pygobject"},
    "ruamel": {"ruamel-yaml"},
    "jose": {"python-jose"},
    "slugify": {"python-slugify"},
    "ipywidgets": {"ipywidgets"},
    "ipython": {"ipython"},
    "jupyter": {"jupyter", "notebook", "jupyterlab"},
    "google": {"protobuf", "google-api-python-client", "google-cloud-storage"},
    "pytorch_lightning": {"pytorch-lightning", "lightning"},
    "lightning": {"lightning", "pytorch-lightning"},
    "hydra": {"hydra-core"},
    "pkg_resources": {"setuptools"},
    "setuptools": {"setuptools"},
    "_distutils_hack": {"setuptools"},
}

# Modules that ship with the notebook/IPython runtime itself; not worth reporting.
RUNTIME_PROVIDED = {"ipython", "ipykernel", "google"}  # "google" is handled leniently (namespace package)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip().lower())


@dataclass
class Dep:
    name: str            # normalised
    raw: str
    spec: str            # "" when no version, otherwise e.g. "==1.2.3" or ">=1.0"
    file: str
    line: int

    @property
    def pin_state(self) -> str:
        """'pinned', 'lower-bound' (only >=/>) or 'unpinned'."""
        s = self.spec.replace(" ", "")
        if not s or s == "*":
            return "unpinned"
        if s.startswith(("==", "===", "~=", "@")) or (s.startswith("=") and not s.startswith("=>")):
            return "pinned"
        if re.match(r"^[\^~]\d", s):
            return "pinned"            # poetry caret/tilde: a bounded range
        if "," in s and ("<" in s) and re.search(r"[<]", s):
            return "pinned"            # a bounded range like >=1.2,<2
        if re.match(r"^(>=|>)", s) and "<" not in s:
            return "lower-bound"
        if s.startswith(("<", "<=", "!=")):
            return "lower-bound"
        return "pinned"


@dataclass
class Declared:
    deps: list[Dep] = field(default_factory=list)
    python_version: str | None = None
    sources: list[str] = field(default_factory=list)      # files that declare dependencies
    python_sources: list[str] = field(default_factory=list)

    @property
    def names(self) -> set[str]:
        return {d.name for d in self.deps}

    def provides(self, import_name: str) -> bool:
        key = import_name.lower()
        candidates = IMPORT_TO_DIST.get(key, set()) | {norm(import_name)}
        if key == "google" and any(n.startswith(("google", "protobuf", "grpcio")) for n in self.names):
            return True
        return bool(candidates & self.names)


_REQ_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)\s*(\[[^\]]*\])?\s*(.*)$")


def _parse_req_line(text: str) -> tuple[str, str] | None:
    text = text.split("#", 1)[0].strip()
    if not text or text.startswith(("-", "git+", "http://", "https://", ".", "/")):
        return None
    text = text.split(";", 1)[0].strip()      # environment markers
    text = re.sub(r"--hash=\S+", "", text).strip()
    m = _REQ_RE.match(text)
    if not m:
        return None
    name, _extras, rest = m.groups()
    rest = rest.strip().rstrip("\\").strip()
    if rest.startswith("@"):
        return name, "@url"
    return name, rest.replace(" ", "")


def _requirements(path: Path, project: Project, declared: Declared, seen: set[Path]) -> None:
    if path in seen or not path.is_file():
        return
    seen.add(path)
    rel = project.rel(path)
    declared.sources.append(rel)
    for n, line in enumerate(project.read_text(path).splitlines(), start=1):
        s = line.strip()
        m = re.match(r"^(?:-r|--requirement)\s+(\S+)", s)
        if m:
            inc = (path.parent / m.group(1)).resolve()
            if inc.is_relative_to(project.root):
                _requirements(inc, project, declared, seen)
            continue
        parsed = _parse_req_line(line)
        if parsed:
            name, spec = parsed
            declared.deps.append(Dep(norm(name), name, spec, rel, n))


def _toml(path: Path, project: Project, declared: Declared) -> None:
    rel = project.rel(path)
    try:
        data = tomllib.loads(project.read_text(path))
    except tomllib.TOMLDecodeError:
        return
    found = False
    proj = data.get("project", {})
    for spec in proj.get("dependencies", []) or []:
        parsed = _parse_req_line(str(spec))
        if parsed:
            declared.deps.append(Dep(norm(parsed[0]), parsed[0], parsed[1], rel, 1))
            found = True
    for group in (proj.get("optional-dependencies") or {}).values():
        for spec in group or []:
            parsed = _parse_req_line(str(spec))
            if parsed:
                declared.deps.append(Dep(norm(parsed[0]), parsed[0], parsed[1], rel, 1))
                found = True
    for group in (data.get("dependency-groups") or {}).values():
        for spec in group or []:
            if isinstance(spec, str) and (parsed := _parse_req_line(spec)):
                declared.deps.append(Dep(norm(parsed[0]), parsed[0], parsed[1], rel, 1))
                found = True
    if proj.get("requires-python"):
        declared.python_version = str(proj["requires-python"])
        declared.python_sources.append(rel)
    poetry = (data.get("tool") or {}).get("poetry") or {}
    for section in ("dependencies", "dev-dependencies"):
        for name, val in (poetry.get(section) or {}).items():
            spec = val if isinstance(val, str) else (val.get("version", "") if isinstance(val, dict) else "")
            if name.lower() == "python":
                declared.python_version = str(spec)
                declared.python_sources.append(rel)
                continue
            declared.deps.append(Dep(norm(name), name, "" if spec in ("", "*") else str(spec), rel, 1))
            found = True
    if found:
        declared.sources.append(rel)


def _env_yaml(path: Path, project: Project, declared: Declared) -> None:
    rel = project.rel(path)
    try:
        data = yaml.safe_load(project.read_text(path)) or {}
    except yaml.YAMLError:
        return
    if not isinstance(data, dict):
        return
    declared.sources.append(rel)

    def handle(item: str, pip: bool) -> None:
        item = item.split("#", 1)[0].strip()
        if not item:
            return
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)\s*(.*)$", item)
        if not m:
            return
        name, spec = m.group(1), m.group(2).replace(" ", "")
        if name.lower() == "python" and not pip:
            declared.python_version = spec or "any"
            declared.python_sources.append(rel)
            return
        if spec and spec[0] == "=" and not spec.startswith("=="):
            spec = "=" + spec          # conda 'numpy=1.26' means pinned
        declared.deps.append(Dep(norm(name), name, spec, rel, 1))

    for item in data.get("dependencies") or []:
        if isinstance(item, str):
            handle(item, False)
        elif isinstance(item, dict):
            for pipitem in item.get("pip") or []:
                if isinstance(pipitem, str):
                    parsed = _parse_req_line(pipitem)
                    if parsed:
                        declared.deps.append(Dep(norm(parsed[0]), parsed[0], parsed[1], rel, 1))


def _pipfile(path: Path, project: Project, declared: Declared) -> None:
    rel = project.rel(path)
    try:
        data = tomllib.loads(project.read_text(path))
    except tomllib.TOMLDecodeError:
        return
    declared.sources.append(rel)
    for section in ("packages", "dev-packages"):
        for name, val in (data.get(section) or {}).items():
            spec = val if isinstance(val, str) else (val.get("version", "") if isinstance(val, dict) else "")
            declared.deps.append(Dep(norm(name), name, "" if spec == "*" else str(spec), rel, 1))
    pv = (data.get("requires") or {}).get("python_version")
    if pv:
        declared.python_version = str(pv)
        declared.python_sources.append(rel)


def _setup_py(path: Path, project: Project, declared: Declared) -> None:
    rel = project.rel(path)
    if path.name == "setup.cfg":
        text = project.read_text(path)
        m = re.search(r"^python_requires\s*=\s*(.+)$", text, re.M)
        if m:
            declared.python_version = m.group(1).strip()
            declared.python_sources.append(rel)
        m = re.search(r"^install_requires\s*=\s*\n((?:[ \t]+.+\n?)+)", text, re.M)
        if m:
            declared.sources.append(rel)
            for line in m.group(1).splitlines():
                parsed = _parse_req_line(line)
                if parsed:
                    declared.deps.append(Dep(norm(parsed[0]), parsed[0], parsed[1], rel, 1))
        return
    try:
        tree = ast.parse(project.read_text(path))
    except (SyntaxError, ValueError):
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "setup":
            for kw in node.keywords:
                if kw.arg == "python_requires" and isinstance(kw.value, ast.Constant):
                    declared.python_version = str(kw.value.value)
                    declared.python_sources.append(rel)
                if kw.arg == "install_requires" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    declared.sources.append(rel)
                    for el in kw.value.elts:
                        if isinstance(el, ast.Constant) and isinstance(el.value, str):
                            parsed = _parse_req_line(el.value)
                            if parsed:
                                declared.deps.append(Dep(norm(parsed[0]), parsed[0], parsed[1], rel, el.lineno))


def read_declared(project: Project) -> Declared:
    declared = Declared()
    seen: set[Path] = set()
    for p in project.dep_files:
        _requirements(p, project, declared, seen)
    if project.pyproject:
        _toml(project.pyproject, project, declared)
    for p in project.env_files:
        _env_yaml(p, project, declared)
    if project.pipfile:
        _pipfile(project.pipfile, project, declared)
    for p in project.setup_files:
        _setup_py(p, project, declared)
    for p in project.pyver_files:
        text = project.read_text(p).strip()
        if text:
            declared.python_version = declared.python_version or text.splitlines()[0]
            declared.python_sources.append(project.rel(p))
    # packages installed by a notebook's own "!pip install" line count as (weakly) declared
    for unit in project.units:
        for cell, line, text in unit.pip_lines:
            args = re.sub(r"^[!%]{1,2}\s*pip\s+install\b", "", text, flags=re.I)
            for tok in args.split():
                if tok.startswith("-"):
                    continue
                parsed = _parse_req_line(tok)
                if parsed:
                    declared.deps.append(Dep(norm(parsed[0]), parsed[0], parsed[1], unit.path, line))
    return declared
