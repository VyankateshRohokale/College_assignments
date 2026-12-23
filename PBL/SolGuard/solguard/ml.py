"""ML layer: estimate how likely a flagged function is really vulnerable, and measure honestly.

Model: standardized features -> logistic regression (default; also gradient boosting and random
forest for comparison). Trained in a fraction of a second on the bundled dataset every time it is
needed, so no pickled model ships with the tool. Evaluation uses grouped cross-validation so that
renamed copies of one template never appear on both sides of a split.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import GroupKFold, LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .analysis import FunctionContext, iter_contexts
from .dataset import Sample, build_samples
from .detectors import FUNCTION_DETECTORS
from .features import FEATURE_NAMES, function_features
from .parser import parse

DEFAULT_MODEL = "logreg"
THRESHOLD = 0.5


def _target_context(sample: Sample) -> FunctionContext:
    unit = parse(sample.code, "<dataset>")
    for ctx in iter_contexts(unit):
        if ctx.fn.name == sample.target:
            return ctx
    raise ValueError(f"target {sample.target!r} not found in sample {sample.group}")


@lru_cache(maxsize=1)
def _dataset():
    samples = build_samples()
    ctxs = [_target_context(s) for s in samples]
    X = np.array([function_features(c) for c in ctxs])
    y = np.array([s.label for s in samples])
    groups = np.array([s.group for s in samples])
    return samples, ctxs, X, y, groups


def make_model(kind: str = DEFAULT_MODEL):
    if kind == "logreg":
        params = {"class_weight": "balanced", "max_iter": 2000, "random_state": 0}
        try:
            clf = LogisticRegression(alpha=2.0, **params)
        except TypeError:  # scikit-learn before 1.10 calls the same setting C = 1/alpha
            clf = LogisticRegression(C=0.5, **params)
        return make_pipeline(StandardScaler(), clf)
    if kind == "gboost":
        return GradientBoostingClassifier(n_estimators=100, max_depth=2, random_state=0)
    if kind == "forest":
        return RandomForestClassifier(n_estimators=200, max_depth=6, random_state=0, class_weight="balanced")
    raise ValueError(f"unknown model {kind!r}")


def _metrics(y_true, y_pred) -> dict:
    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 3),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 3),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 3),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 3),
    }


def cross_validate(kind: str = DEFAULT_MODEL, scheme: str = "group5") -> dict:
    """Out-of-fold metrics. scheme: 'group5' (5-fold GroupKFold) or 'loto' (leave one template out)."""
    _, _, X, y, groups = _dataset()
    splitter = LeaveOneGroupOut() if scheme == "loto" else GroupKFold(n_splits=5)
    pred = np.zeros_like(y)
    for tr, te in splitter.split(X, y, groups):
        m = make_model(kind).fit(X[tr], y[tr])
        pred[te] = (m.predict_proba(X[te])[:, 1] >= THRESHOLD).astype(int)
    return _metrics(y, pred)


def rule_baseline() -> dict:
    """Detectors alone (any medium/high finding in the target function => vulnerable)."""
    samples, ctxs, _, y, _ = _dataset()
    pred = []
    for ctx in ctxs:
        hits = [f for det in FUNCTION_DETECTORS for f in det(ctx) if f.severity in ("medium", "high")]
        pred.append(1 if hits else 0)
    return _metrics(y, np.array(pred))


def dataset_summary() -> dict:
    samples, _, _, y, groups = _dataset()
    return {
        "samples": int(len(y)),
        "templates": int(len(set(groups))),
        "vulnerable": int(y.sum()),
        "safe": int(len(y) - y.sum()),
        "features": len(FEATURE_NAMES),
    }


def evaluate() -> dict:
    return {
        "dataset": dataset_summary(),
        "rule_based_detectors": rule_baseline(),
        "cross_validation_group5": {k: cross_validate(k, "group5") for k in ("logreg", "gboost", "forest")},
        "cross_validation_leave_one_template_out": {k: cross_validate(k, "loto") for k in ("logreg", "gboost", "forest")},
        "note": (
            "Small hand-written dataset authored alongside the detectors; scores are optimistic and "
            "are not a benchmark on real-world contracts."
        ),
    }


class Scorer:
    def __init__(self, kind: str = DEFAULT_MODEL):
        _, _, X, y, _ = _dataset()
        self.model = make_model(kind).fit(X, y)

    def score(self, ctx: FunctionContext) -> float:
        return float(self.model.predict_proba([function_features(ctx)])[0][1])


@lru_cache(maxsize=1)
def get_scorer() -> Scorer:
    return Scorer()
