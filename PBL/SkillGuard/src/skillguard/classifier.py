"""Tiny text classifier (TF-IDF + logistic regression) for prompt-injection-like text.

It is a second opinion on top of the regex rules: it lowers the severity of
regex hits that look like documentation, and flags suspicious lines the regexes
miss. The training set is small and hand-written; see README for measured numbers.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline


def load_labelled(name: str) -> tuple[list[str], list[int]]:
    raw = resources.files("skillguard.data").joinpath(name).read_text(encoding="utf-8")
    texts, labels = [], []
    for line in raw.splitlines():
        if line.strip():
            labels.append(int(line[0]))
            texts.append(line[2:].strip())
    return texts, labels


def build_pipeline() -> Pipeline:
    features = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
        ]
    )
    params = {"class_weight": "balanced", "max_iter": 1000}
    try:
        clf = LogisticRegression(alpha=0.1, **params)
    except TypeError:  # scikit-learn before 1.10 calls the same setting C = 1/alpha
        clf = LogisticRegression(C=10, **params)
    return Pipeline([("features", features), ("clf", clf)])


@lru_cache(maxsize=1)
def _model() -> Pipeline:
    texts, labels = load_labelled("train.txt")
    return build_pipeline().fit(texts, labels)


def score(text: str) -> float:
    """Probability (0..1) that `text` is an instruction aimed at hijacking an agent."""
    return float(_model().predict_proba([text])[0][1])
