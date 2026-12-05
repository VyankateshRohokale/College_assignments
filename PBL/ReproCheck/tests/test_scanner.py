"""One test group per rule, plus scoring. Projects are built in tmp_path from the GOOD baseline."""

from conftest import GOOD, SAMPLES, notebook, rules_of

from reprocheck.scanner import scan


def test_baseline_project_is_clean(project):
    r = scan(project())
    assert rules_of(r) == []
    assert r.score == 100 and r.rating == "Reproducible"


# ------------------------------------------------------------ environment: RC001 RC002 RC003 RC004
def test_rc001_undeclared_import(project):
    r = scan(project({"extra.py": "import seaborn\n"}))
    assert "RC001" in rules_of(r)
    assert "seaborn" in next(f for f in r.findings if f.rule_id == "RC001").message


def test_rc001_import_name_differs_from_package_name(project):
    assert "RC001" not in rules_of(scan(project({"m.py": "from sklearn.cluster import KMeans\nimport yaml\n",
                                                 "requirements.txt": "scikit-learn==1.5.0\nPyYAML==6.0.1\nnumpy==1.26.4\n"})))


def test_rc001_stdlib_local_and_optional_imports_are_not_flagged(project):
    code = ("import os, json\nimport helpers\n"
            "try:\n    import ujson\nexcept ImportError:\n    ujson = None\n")
    assert "RC001" not in rules_of(scan(project({"m.py": code, "helpers.py": "x = 1\n"})))


def test_rc002_no_dependency_file(project):
    r = scan(project({"m.py": "import pandas\n"}, remove=("requirements.txt",)))
    assert "RC002" in rules_of(r)
    assert "RC001" not in rules_of(r)


def test_rc002_not_raised_when_only_stdlib(project):
    r = scan(project({"main.py": "import os\n"}, remove=("requirements.txt",)))
    assert "RC002" not in rules_of(r)


def test_rc003_unpinned_and_lower_bound(project):
    r = scan(project({"requirements.txt": "numpy\npandas>=2.0\nscikit-learn==1.5.0\n"}))
    hits = [f for f in r.findings if f.rule_id == "RC003"]
    assert len(hits) == 2
    assert {f.severity for f in hits} == {"medium", "low"}


def test_rc003_conda_environment_pin_styles(project):
    env = "name: x\ndependencies:\n  - python=3.11\n  - numpy=1.26\n  - pandas\n  - pip:\n    - scipy==1.13.0\n"
    r = scan(project({"environment.yml": env}, remove=("requirements.txt",)))
    msgs = [f.message for f in r.findings if f.rule_id == "RC003"]
    assert len(msgs) == 1 and "pandas" in msgs[0]


def test_rc003_pyproject_dependencies(project):
    toml = '[project]\nname="x"\nrequires-python=">=3.11"\ndependencies=["numpy==1.26.4","pandas"]\n'
    r = scan(project({"pyproject.toml": toml}, remove=("requirements.txt",)))
    assert [f.message for f in r.findings if f.rule_id == "RC003"][0].startswith("`pandas`")


def test_rc004_python_version(project):
    no_ver = scan(project(remove=("README.md",)))
    assert "RC004" in rules_of(no_ver)
    assert "RC004" not in rules_of(scan(project({".python-version": "3.11.9\n"}, remove=())))
    assert "RC004" not in rules_of(scan(project({"README.md": "Python 3.12\n\n```\npython main.py\n```\n"})))


# ------------------------------------------------------------ randomness: RC010 RC011 RC012
def test_rc010_unseeded_numpy_and_random(project):
    code = "import random\nimport numpy as np\nx = np.random.rand(3)\ny = random.random()\n"
    r = scan(project({"main.py": code}))
    msgs = " ".join(f.message for f in r.findings if f.rule_id == "RC010")
    assert "NumPy" in msgs and "random module" in msgs


def test_rc010_seed_anywhere_in_project_counts(project):
    files = {"main.py": "import numpy as np\nx = np.random.rand(3)\n", "setup_env.py": "import numpy as np\nnp.random.seed(0)\n"}
    assert "RC010" not in rules_of(scan(project(files)))


def test_rc010_default_rng_without_seed(project):
    assert "RC010" in rules_of(scan(project({"main.py": "import numpy as np\nrng = np.random.default_rng()\n"})))
    assert "RC010" not in rules_of(scan(project({"main.py": "import numpy as np\nrng = np.random.default_rng(7)\n"})))


def test_rc010_torch_and_tensorflow(project):
    code = "import torch\nimport tensorflow as tf\na = torch.randn(3)\nb = tf.random.normal([2])\n"
    msgs = " ".join(f.message for f in scan(project({"main.py": code})).findings if f.rule_id == "RC010")
    assert "PyTorch" in msgs and "TensorFlow" in msgs
    seeded = code + "torch.manual_seed(1)\ntf.random.set_seed(1)\n"
    assert "RC010" not in rules_of(scan(project({"main.py": seeded})))


def test_rc011_sklearn_random_state(project):
    bad = "from sklearn.model_selection import train_test_split\ntrain_test_split([1, 2, 3, 4])\n"
    good = "from sklearn.model_selection import train_test_split\ntrain_test_split([1, 2, 3, 4], random_state=3)\n"
    assert "RC011" in rules_of(scan(project({"main.py": bad})))
    assert "RC011" not in rules_of(scan(project({"main.py": good})))


def test_rc011_none_counts_and_kfold_needs_shuffle(project):
    code = ("from sklearn.ensemble import RandomForestClassifier\nfrom sklearn.model_selection import KFold\n"
            "RandomForestClassifier(random_state=None)\nKFold(n_splits=3)\nKFold(n_splits=3, shuffle=True)\n")
    hits = [f for f in scan(project({"main.py": code})).findings if f.rule_id == "RC011"]
    assert len(hits) == 2


def test_rc012_seed_from_clock(project):
    code = "import random, time\nrandom.seed(time.time())\nx = random.random()\n"
    assert "RC012" in rules_of(scan(project({"main.py": code})))


# ------------------------------------------------------------ data and paths: RC020 RC030
def test_rc020_absolute_paths(project):
    for p in ("/Users/ana/data/x.csv", "C:\\\\Users\\\\Ana\\\\x.csv", "/content/drive/MyDrive/x.csv", "/home/ana/x.csv"):
        r = scan(project({"main.py": f"path = {p!r}\n"}))
        assert "RC020" in rules_of(r), p
    assert "RC020" not in rules_of(scan(project({"main.py": "path = 'data/x.csv'\n"})))


def test_rc020_docstring_is_ignored(project):
    assert "RC020" not in rules_of(scan(project({"main.py": '"""Run from /Users/ana/proj"""\nx = 1\n'})))


def test_rc030_missing_data_file(project):
    r = scan(project({"main.py": "import pandas as pd\ndf = pd.read_csv('data/missing.csv')\n"}))
    assert "RC030" in rules_of(r)


def test_rc030_not_flagged_when_file_exists_or_documented_or_produced(project):
    exists = scan(project({"main.py": "import pandas as pd\ndf = pd.read_csv('data/a.csv')\n", "data/a.csv": "x\n1\n"}))
    assert "RC030" not in rules_of(exists)
    documented = scan(project({"main.py": "import pandas as pd\ndf = pd.read_csv('raw.csv')\n",
                               "README.md": GOOD["README.md"] + "\nDownload raw.csv from the lab server.\n"}))
    assert "RC030" not in rules_of(documented)
    produced = scan(project({"main.py": "import pandas as pd\ndf = pd.DataFrame({'a': [1]})\ndf.to_csv('out.csv')\n"
                                         "pd.read_csv('out.csv')\n"}))
    assert "RC030" not in rules_of(produced)


def test_rc030_download_step_and_write_mode(project):
    downloads = "import urllib.request\nurllib.request.urlretrieve('http://x/y', 'a.csv')\nopen('a.csv')\n"
    assert "RC030" not in rules_of(scan(project({"main.py": downloads})))
    assert "RC030" not in rules_of(scan(project({"main.py": "open('new.txt', 'w').write('hi')\n"})))


def test_rc030_path_built_with_join_and_pathlib(project):
    code = ("import os\nfrom pathlib import Path\nimport pandas as pd\n"
            "pd.read_csv(os.path.join('data', 'gone.csv'))\npd.read_csv(Path('data') / 'gone2.csv')\n")
    assert rules_of(scan(project({"main.py": code}))).count("RC030") == 2


def test_rc030_is_skipped_for_a_single_file(project):
    f = project({"one.py": "import pandas as pd\npd.read_csv('nowhere.csv')\n"}) / "one.py"
    r = scan(f)
    assert "RC030" not in rules_of(r) and r.single_file and r.notes


# ------------------------------------------------------------ notebooks: RC040-RC044
def test_rc040_never_run(project):
    nb = notebook([("import numpy as np\n", None), ("x = 1\n", None)])
    assert "RC040" in rules_of(scan(project({"a.ipynb": nb})))


def test_rc041_out_of_order_and_clean_order(project):
    bad = notebook([("a = 1\n", 3), ("b = a\n", 1)])
    good = notebook([("a = 1\n", 1), ("b = a\n", 2)])
    assert "RC041" in rules_of(scan(project({"a.ipynb": bad})))
    assert not {"RC040", "RC041", "RC042", "RC043"} & set(rules_of(scan(project({"a.ipynb": good}))))


def test_rc042_partly_run(project):
    nb = notebook([("a = 1\n", 1), ("b = 2\n", None)])
    assert "RC042" in rules_of(scan(project({"a.ipynb": nb})))


def test_rc043_gaps_and_late_start(project):
    gap = notebook([("a = 1\n", 1), ("b = 2\n", 5)])
    late = notebook([("a = 1\n", 4)])
    assert "RC043" in rules_of(scan(project({"a.ipynb": gap})))
    assert "RC043" in rules_of(scan(project({"b.ipynb": late})))


def test_rc044_use_before_define(project):
    nb = notebook([("print(total)\n", 1), ("total = 3\n", 2)])
    r = scan(project({"a.ipynb": nb}))
    hit = next(f for f in r.findings if f.rule_id == "RC044")
    assert "total" in hit.message and hit.cell == 1


def test_rc044_ignores_functions_comprehensions_builtins_and_imports(project):
    nb = notebook([("def f():\n    return later\n", 1), ("xs = [i * 2 for i in range(3)]\nprint(len(xs))\n", 2),
                   ("import math\nlater = math.pi\n", 3)])
    assert "RC044" not in rules_of(scan(project({"a.ipynb": nb})))


def test_notebook_magics_and_shell_lines_do_not_break_parsing(project):
    nb = notebook([("%matplotlib inline\n!pip install tqdm==4.66.1\nimport tqdm\nfiles = !ls\n", 1)])
    r = scan(project({"a.ipynb": nb}))
    assert "RC099" not in rules_of(r)
    assert "RC001" not in rules_of(r)          # tqdm was installed by the notebook's own pip line


# ------------------------------------------------------------ time and order: RC050 RC051 RC052
def test_rc050_clock(project):
    code = "from datetime import datetime\nstamp = datetime.now()\n"
    assert "RC050" in rules_of(scan(project({"main.py": code})))


def test_rc051_set_iteration(project):
    code = "items = ['b', 'a']\nfor x in set(items):\n    pass\nys = list(set(items))\nzs = sorted(set(items))\n"
    assert rules_of(scan(project({"main.py": code}))).count("RC051") == 2


def test_rc052_unsorted_listing(project):
    bad = "import os\nfiles = os.listdir('.')\n"
    good = "import os\nfiles = sorted(os.listdir('.'))\n"
    assert "RC052" in rules_of(scan(project({"main.py": bad})))
    assert "RC052" not in rules_of(scan(project({"main.py": good})))


# ------------------------------------------------------------ project: RC060 RC070 RC080 RC099
def test_rc060_readme_missing_or_without_steps(project):
    assert "RC060" in rules_of(scan(project(remove=("README.md",))))
    assert "RC060" in rules_of(scan(project({"README.md": "# Title\n\nJust a title and some words.\n"})))
    assert "RC060" not in rules_of(scan(project()))


def test_rc070_hard_coded_credentials(project):
    r = scan(project({"main.py": "API_KEY = 'a8f3k29dj4h7s1q0'\nimport os\nTOKEN = os.environ['TOKEN']\n"}))
    hits = [f for f in r.findings if f.rule_id == "RC070"]
    assert len(hits) == 1
    assert "a8f3k29dj4h7s1q0" not in hits[0].message          # the secret itself is never echoed back


def test_rc070_patterns_and_placeholders(project):
    aws = "creds = 'AKIAABCDEFGHIJKLMNOP'\n"
    assert "RC070" in rules_of(scan(project({"main.py": aws})))
    assert "RC070" not in rules_of(scan(project({"main.py": "API_KEY = 'YOUR_API_KEY_HERE'\n"})))


def test_rc080_license(project):
    assert "RC080" in rules_of(scan(project(remove=("LICENSE",))))
    assert "RC080" not in rules_of(scan(project()))


def test_rc099_unparseable_file_is_reported_not_fatal(project):
    r = scan(project({"broken.py": "def f(:\n"}))
    assert "RC099" in rules_of(r)


def test_the_scanned_code_is_never_executed(project, tmp_path):
    marker = tmp_path / "executed.txt"
    code = f"open({str(marker)!r}, 'w').write('boom')\nimport os\nos.system('touch {marker}')\n"
    scan(project({"evil.py": code}))
    assert not marker.exists()


# ------------------------------------------------------------ scoring
def test_score_caps_per_rule_and_rating_bands(project):
    many = "\n".join(f"x{i} = '/Users/a/f{i}.csv'" for i in range(20)) + "\n"      # 20 RC020 hits (medium)
    r = scan(project({"main.py": many}))
    assert r.score == 100 - 9                                  # medium rule is capped at 9 points
    assert r.rating == "Reproducible"


def test_checklist_is_ordered_by_points(project):
    r = scan(project({"main.py": "import random\nrandom.random()\nx = '/Users/a/b.csv'\n"}, remove=("requirements.txt",)))
    pts = [c.points for c in r.checklist()]
    assert pts == sorted(pts, reverse=True) and pts[0] > 0


def test_json_output_has_the_documented_shape(project):
    d = scan(project({"main.py": "import random\nrandom.random()\n"})).to_dict()
    assert {"target", "score", "rating", "files_scanned", "counts", "checklist", "findings"} <= set(d)
    assert {"rule_id", "severity", "file", "line", "message", "fix", "title"} <= set(d["findings"][0])


# ------------------------------------------------------------ the four bundled samples (numbers quoted in the README)
def test_sample_scores():
    expected = {"clean_study": (100, "Reproducible"), "nearly_ok": (88, "Needs work"),
                "notebook_hidden_state": (66, "Unlikely to reproduce"), "messy_lab": (23, "Unlikely to reproduce")}
    for name, (score, rating) in expected.items():
        r = scan(SAMPLES / name)
        assert (r.score, r.rating) == (score, rating), name


def test_sample_rule_sets():
    assert rules_of(scan(SAMPLES / "clean_study")) == []
    assert set(rules_of(scan(SAMPLES / "nearly_ok"))) == {"RC003", "RC004", "RC011", "RC052"}
    assert {"RC041", "RC042", "RC044"} <= set(rules_of(scan(SAMPLES / "notebook_hidden_state")))
    assert {"RC002", "RC010", "RC011", "RC020", "RC030", "RC060", "RC070"} <= set(rules_of(scan(SAMPLES / "messy_lab")))
