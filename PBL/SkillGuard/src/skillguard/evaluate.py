"""Measure the classifier: 5-fold cross-validation on train.txt and a separately worded held-out set.

Run: python -m skillguard.evaluate
"""

from __future__ import annotations

from sklearn.metrics import precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from .classifier import build_pipeline, load_labelled


def _report(name: str, y_true: list[int], y_pred) -> None:
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
    acc = sum(int(a == b) for a, b in zip(y_true, y_pred)) / len(y_true)
    print(f"{name:<22} n={len(y_true):<4} accuracy={acc:.3f} precision={p:.3f} recall={r:.3f} f1={f:.3f}")


def main() -> None:
    x_train, y_train = load_labelled("train.txt")
    x_held, y_held = load_labelled("heldout.txt")
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=0)
    _report("5-fold CV (train)", y_train, cross_val_predict(build_pipeline(), x_train, y_train, cv=cv))
    model = build_pipeline().fit(x_train, y_train)
    _report("held-out (new wording)", y_held, model.predict(x_held))


if __name__ == "__main__":
    main()
