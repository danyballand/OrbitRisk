"""Local, additive explanations of a fitted forest's raw class-1 score."""

from typing import Any

import numpy as np


def explain(forest: Any, query: np.ndarray[Any, Any]) -> tuple[float, np.ndarray[Any, Any]]:
    """Attribute each parent-to-child probability change to the split variable.

    The weighted class proportions already incorporate bootstrap and class weights.
    Averaging telescoping paths gives the mean root plus signed contributions
    in probability units, before any recalibration. These are not causal effects.
    """
    from sklearn.ensemble import RandomForestClassifier

    if (
        not isinstance(forest, RandomForestClassifier)
        or not getattr(forest, "estimators_", None)
        or forest.n_outputs_ != 1
        or not np.array_equal(forest.classes_, [0, 1])
    ):
        raise ValueError("Forêt entraînée avec les seules classes 0 et 1 attendue.")
    if (
        not isinstance(query, np.ndarray)
        or query.ndim != 2
        or not len(query)
        or query.shape[1] != forest.n_features_in_
        or query.dtype.kind not in "iuf"
    ):
        raise ValueError("Matrice de mesures incompatible avec la forêt.")
    # Match sklearn's float32 features and float64 thresholds, including near ties.
    with np.errstate(over="ignore"):
        matrix = np.asarray(query, dtype=np.float32)
    if not np.isfinite(matrix).all():
        raise ValueError("Mesure absente, non finie ou hors limites.")

    # Small departmental batches benefit from scalar access to Python lists.
    samples = matrix.tolist()
    contributions = [[0.0] * forest.n_features_in_ for _ in samples]
    root = 0.0
    for estimator in forest.estimators_:
        tree = estimator.tree_
        left, right = tree.children_left.tolist(), tree.children_right.tolist()
        variables, thresholds = tree.feature.tolist(), tree.threshold.tolist()
        probabilities = tree.value[:, 0, 1].tolist()
        root += probabilities[0]
        for sample, effects in zip(samples, contributions, strict=True):
            node = 0
            while left[node] != -1:
                feature = variables[node]
                child = left[node] if sample[feature] <= thresholds[node] else right[node]
                effects[feature] += probabilities[child] - probabilities[node]
                node = child

    count = len(forest.estimators_)
    return root / count, np.asarray(contributions, dtype=np.float64) / count
