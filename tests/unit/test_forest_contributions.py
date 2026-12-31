"""Path attribution on raw forest scores, including weighted and repeated splits."""

from typing import Any

import numpy as np
import pytest

from orbitrisk.timeseries.forest_contributions import explain

ensemble = pytest.importorskip("sklearn.ensemble")


def test_weighted_split_changes_are_assigned_to_the_right_variable() -> None:
    # One positive with weight 3, three negatives with weight 1. The root
    # probability is 1/2, then 3/4 in the branch requiring a second split.
    x = np.array([[0, 0, 1], [0, 1, 1], [1, 0, 1], [1, 1, 1]])
    forest = ensemble.RandomForestClassifier(
        n_estimators=1, bootstrap=False, max_features=None, random_state=24
    ).fit(x, [0, 0, 0, 1], sample_weight=[1, 1, 1, 3])
    root, effects = explain(forest, x)
    first = forest.estimators_[0].tree_.feature[0]
    second = 1 - first
    assert root == pytest.approx(0.5)
    np.testing.assert_allclose(effects[:, first], np.where(x[:, first], 0.25, -0.5))
    np.testing.assert_allclose(effects[:, second], np.where(x[:, first], x[:, second] - 0.75, 0))
    np.testing.assert_array_equal(effects[:, 2], 0)


def test_repeated_splits_accumulate_and_thresholds_use_float32_inputs() -> None:
    x = np.arange(6).reshape(-1, 1)
    forest = ensemble.RandomForestClassifier(n_estimators=1, bootstrap=False, random_state=24)
    forest.fit(x, [0, 1, 0, 1, 0, 1])
    query = np.array([[0.5 + 1e-10], [0.50001], [3.0], [4.0]])
    root, effects = explain(forest, query)
    assert root == pytest.approx(0.5)
    np.testing.assert_allclose(effects[:, 0], [-0.5, 0.5, 0.5, -0.5])
    np.testing.assert_allclose(root + effects[:, 0], forest.predict_proba(query)[:, 1])


@pytest.mark.parametrize("min_leaf", [6, 200])
def test_balanced_forest_reconstructs_unseen_predictions_even_without_splits(
    min_leaf: int,
) -> None:
    rng = np.random.default_rng(42)
    x = rng.normal(size=(200, 8))
    forest = ensemble.RandomForestClassifier(
        n_estimators=96,
        min_samples_leaf=min_leaf,
        max_depth=7,
        class_weight="balanced_subsample",
        random_state=24,
    ).fit(x, (x[:, 2] * x[:, 3] > 0.3).astype(int))
    query = rng.normal(size=(11, 8))
    root, effects = explain(forest, query)
    assert root == pytest.approx(0.5)
    assert effects.shape == query.shape
    if min_leaf == 200:
        np.testing.assert_array_equal(effects, 0)
    np.testing.assert_allclose(
        root + effects.sum(axis=1), forest.predict_proba(query)[:, 1], rtol=0, atol=1e-10
    )


def test_invalid_forests_and_measurements() -> None:
    def fitted(labels: list[Any]) -> Any:
        return ensemble.RandomForestClassifier(n_estimators=1, random_state=24).fit(x, labels)

    x = np.arange(3).reshape(-1, 1)
    for forest in (
        None,
        ensemble.RandomForestClassifier(),
        fitted([0, 0, 0]),
        fitted([1, 2, 1]),
        fitted([0, 1, 2]),
        fitted([[0, 1], [0, 0], [1, 1]]),
    ):
        with pytest.raises(ValueError, match="Forêt"):
            explain(forest, x)
    valid = fitted([0, 1, 0])
    for query in (
        np.empty((0, 1)),
        np.ones((2, 2)),
        np.ones(2),
        np.array([[True]]),
        np.array([["1"]]),
        np.array([[np.inf]]),
        np.array([[np.nan]]),
        np.array([[1e40]]),
    ):
        with pytest.raises(ValueError, match="Matrice|Mesure"):
            explain(valid, query)
