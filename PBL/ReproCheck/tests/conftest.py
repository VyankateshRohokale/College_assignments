import json
from pathlib import Path

import pytest

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def write(root: Path, files: dict[str, str | bytes]) -> Path:
    for name, content in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8")
    return root


def notebook(cells: list[tuple[str, int | None]]) -> str:
    """Build a notebook JSON string from (source, execution_count) pairs."""
    return json.dumps({
        "cells": [{"cell_type": "code", "execution_count": n, "metadata": {}, "outputs": [],
                   "source": src.splitlines(True)} for src, n in cells],
        "metadata": {}, "nbformat": 4, "nbformat_minor": 5,
    })


# a project that triggers none of the rules, used as the base for single-rule tests
GOOD = {
    "README.md": "# Study\n\nTested with Python 3.11.\n\n```\npip install -r requirements.txt\npython main.py\n```\n",
    "requirements.txt": "numpy==1.26.4\npandas==2.2.2\nscikit-learn==1.5.0\n",
    "LICENSE": "MIT License\n",
    "main.py": "import numpy as np\n\nnp.random.seed(1)\nprint(np.random.rand(2))\n",
}


@pytest.fixture
def project(tmp_path):
    """Return a function: project(extra_files, remove=()) -> path of a fresh project based on GOOD."""
    def build(extra: dict | None = None, remove: tuple[str, ...] = ()):
        files = {k: v for k, v in GOOD.items() if k not in remove}
        files.update(extra or {})
        return write(tmp_path / "proj", files)
    return build


def rules_of(result) -> list[str]:
    return [f.rule_id for f in result.findings]
