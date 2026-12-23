"""Optional small scikit-learn model trained on SYNTHETIC tampered/untampered images.

It only sees pixel-based signal measurements (not metadata) and is shown next to the rule-based score as
"model probability". Because its training data is synthetic, treat its numbers as a sanity check, not as
real-world accuracy.  Train with:  fmc train
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

MODEL_PATH = Path(__file__).parent / "model" / "fmc_model.json"
METRICS_PATH = Path(__file__).parent / "model" / "metrics.json"
_cache = {}


def features(sigs) -> list[float]:
    d = {s.name: s for s in sigs}

    def raw(n, k):
        return float(d[n].raw.get(k, 0.0)) if n in d else 0.0

    def sc(n):
        return float(d[n].score or 0.0) if n in d else 0.0

    return [raw("ela", "ratio"), raw("ela", "p99"), raw("noise", "largest_frac"), sc("copy_move"),
            float(np.log1p(raw("copy_move", "matches"))), raw("jpeg", "offgrid_frac"), raw("jpeg", "periodicity")]


def _chunk(args):
    kind, n, seed, source = args
    from . import analyzer, synth
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        data, label, _k = synth.make_sample(rng, kind, source=source)
        r = analyzer.analyze_image(data, use_model=False)
        rows.append((features(r.signals), label, kind, r.score))
    return rows


def make_dataset(n_per_kind: int, seed: int, source: str | None = None):
    """Balanced: as many authentic images as tampered ones (n_per_kind of each tamper type)."""
    from concurrent.futures import ProcessPoolExecutor
    from . import synth
    jobs, step = [], 25
    for ki, kind in enumerate(synth.KINDS):
        total = n_per_kind * (3 if kind == "authentic" else 1)
        for ci, start in enumerate(range(0, total, step)):
            jobs.append((kind, min(step, total - start), seed * 100003 + ki * 1009 + ci, source))
    with ProcessPoolExecutor() as ex:
        rows = [r for chunk in ex.map(_chunk, jobs) for r in chunk]
    X = np.array([r[0] for r in rows]); y = np.array([r[1] for r in rows])
    kinds = np.array([r[2] for r in rows]); rule = np.array([r[3] for r in rows])
    return X, y, kinds, rule


def _fit(X, y):
    from sklearn.ensemble import GradientBoostingClassifier
    return GradientBoostingClassifier(n_estimators=150, max_depth=3, random_state=0).fit(X, y)


def _metrics(clf, X, y, rule):
    from sklearn.metrics import accuracy_score, roc_auc_score
    p = clf.predict_proba(X)[:, 1]
    # rule-based accuracy at the threshold that is best on this very set (so it is, if anything, optimistic)
    best = max(((accuracy_score(y, rule >= t), t) for t in range(10, 90, 2)), key=lambda a: a[0])
    return {"n": int(len(y)), "model_accuracy": round(float(accuracy_score(y, p >= 0.5)), 3),
            "model_auc": round(float(roc_auc_score(y, p)), 3), "rule_auc": round(float(roc_auc_score(y, rule)), 3),
            "rule_best_threshold": best[1], "rule_accuracy_at_best_threshold": round(float(best[0]), 3)}


def train(n_per_kind: int = 100, seed: int = 0, progress=print) -> dict:
    progress(f"generating {4 * n_per_kind} mixed + {2 * 4 * (n_per_kind // 2)} per-source synthetic images ...")
    X, y, kinds, rule = make_dataset(n_per_kind, seed)
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(y)); cut = int(0.7 * len(y))
    tr, te = idx[:cut], idx[cut:]
    clf = _fit(X[tr], y[tr])
    out = {"holdout_mixed": _metrics(clf, X[te], y[te], rule[te])}
    per_kind = {k: round(float((clf.predict_proba(X[te][kinds[te] == k])[:, 1] >= 0.5).mean()), 3)
                for k in sorted(set(kinds))}
    out["holdout_fraction_flagged_by_kind"] = per_kind
    m = n_per_kind // 2
    Xp, yp, _, rp = make_dataset(m, seed + 1, "photo")
    Xr, yr, _, rr = make_dataset(m, seed + 2, "proc")
    out["train_proc_test_photo"] = _metrics(_fit(Xr, yr), Xp, yp, rp)
    out["train_photo_test_proc"] = _metrics(_fit(Xp, yp), Xr, yr, rr)
    final = _fit(X, y)                      # ship the model trained on everything
    MODEL_PATH.parent.mkdir(exist_ok=True)
    MODEL_PATH.write_text(json.dumps(export_model(final)))
    out["note"] = ("Synthetic data only (2 sample photos + procedural images, tamper types: splice, copy-move, "
                   "retouch). Not real-world accuracy.")
    METRICS_PATH.write_text(json.dumps(out, indent=2))
    return out


def export_model(clf) -> dict:
    """The fitted trees as plain numbers. A pickled model only loads in the scikit-learn version that wrote it."""
    p = float(clf.init_.class_prior_[1])
    trees = [e.tree_ for e in clf.estimators_[:, 0]]
    return {"init": float(np.log(p / (1 - p))), "learning_rate": clf.learning_rate,
            "trees": [{"feature": t.feature.tolist(), "threshold": t.threshold.tolist(),
                       "left": t.children_left.tolist(), "right": t.children_right.tolist(),
                       "value": t.value[:, 0, 0].tolist()} for t in trees]}


def model_probability(m: dict, x: list[float]) -> float:
    """Walk every tree, add up the leaf values and squash the sum to 0..1 (same result as scikit-learn)."""
    x = np.asarray(x, dtype=np.float32)
    total = m["init"]
    for t in m["trees"]:
        i = 0
        while t["left"][i] != -1:           # -1 marks a leaf
            i = t["left"][i] if x[t["feature"][i]] <= t["threshold"][i] else t["right"][i]
        total += m["learning_rate"] * t["value"][i]
    return float(1 / (1 + np.exp(-total)))


def predict_proba(sigs) -> float | None:
    if "model" not in _cache:
        _cache["model"] = json.loads(MODEL_PATH.read_text()) if MODEL_PATH.exists() else None
    m = _cache["model"]
    return None if m is None else model_probability(m, features(sigs))
