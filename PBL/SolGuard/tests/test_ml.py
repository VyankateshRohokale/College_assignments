import pytest

from solguard.dataset import build_samples
from solguard.features import FEATURE_NAMES, function_features
from solguard.ml import _dataset, _target_context, cross_validate, dataset_summary, get_scorer, rule_baseline
from solguard.scanner import scan_source


def test_every_sample_parses_and_has_its_target():
    samples = build_samples()
    assert len(samples) >= 150
    for s in samples:
        ctx = _target_context(s)
        assert len(function_features(ctx)) == len(FEATURE_NAMES)


def test_dataset_is_balanced_enough_and_grouped():
    d = dataset_summary()
    assert d["vulnerable"] >= 60 and d["safe"] >= 60
    assert d["templates"] >= 50  # variants of a template share a group


def test_grouped_cv_has_no_group_split_across_folds():
    from sklearn.model_selection import GroupKFold

    _, _, X, y, g = _dataset()
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        assert not set(g[tr]) & set(g[te])


@pytest.mark.parametrize("scheme", ["group5", "loto"])
def test_logreg_cv_floor(scheme):
    m = cross_validate("logreg", scheme)
    # honest but loose floor: guards against the ML layer silently breaking
    assert m["precision"] >= 0.7 and m["recall"] >= 0.8 and m["f1"] >= 0.75


def test_rule_baseline_is_strong_on_its_own_dataset():
    assert rule_baseline()["f1"] >= 0.9


def test_scorer_separates_vulnerable_from_safe_on_average():
    scorer = get_scorer()
    _, ctxs, _, y, _ = _dataset()
    scores = [scorer.score(c) for c in ctxs]
    pos = sum(s for s, l in zip(scores, y) if l) / y.sum()
    neg = sum(s for s, l in zip(scores, y) if not l) / (len(y) - y.sum())
    assert pos > 0.8 and neg < 0.2


def test_findings_carry_ml_score_only_when_enabled():
    src = "pragma solidity 0.8.20;\ncontract T { function k() public { selfdestruct(payable(msg.sender)); } }"
    with_ml = scan_source(src, "t.sol", use_ml=True)
    without = scan_source(src, "t.sol", use_ml=False)
    f = next(x for x in with_ml if x.id == "SG005")
    assert 0.0 <= f.ml_score <= 1.0 and f.ml_verdict in ("likely", "unlikely")
    assert all(x.ml_score is None for x in without)
