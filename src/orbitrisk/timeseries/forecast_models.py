"""Fit on the supplied training fold only and score portable JSON models.

The linear estimator uses standardized float64 inputs. Each tree uses raw
float32 inputs and float64 thresholds, as in scikit-learn. Tree values are
the conditional mean or the probability of class 1, never hard votes.
"""

import math
from typing import Any

import numpy as np

Data = dict[str, Any]
_MINIMUM = {"yield_ha": 0.0, "change_pct": -100.0}
_BINARY = "drop_10"
_MAX_INPUT = float(np.finfo(np.float32).max)


def _number(value: object, key: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float | np.integer | np.floating)
        or not -_MAX_INPUT <= value <= _MAX_INPUT
    ):
        raise ValueError(f"Valeur absente, non finie ou hors limites pour « {key} ».")
    return float(value)


def _vector(features: list[str], x: object) -> list[float]:
    if not isinstance(x, dict):
        raise ValueError("Variables explicatives absentes.")
    return [_number(x.get(k), k) for k in features]


def _tree(tree: Any, binary: bool) -> Data:
    # sklearn 1.8 stores the normalized class proportions at each node.
    return dict(
        feature=tree.feature.tolist(),
        threshold=tree.threshold.tolist(),
        children_left=tree.children_left.tolist(),
        children_right=tree.children_right.tolist(),
        value=tree.value[:, 0, int(binary)].tolist(),
    )


def fit(target: str, features: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Fit both estimators using only the named x columns and the y vector."""
    import sklearn
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.preprocessing import StandardScaler

    binary = target == _BINARY
    if not binary and target not in _MINIMUM:
        raise ValueError("Cible inconnue.")
    if not rows:
        raise ValueError("Aucune ligne d’apprentissage.")
    if (
        not isinstance(features, list)
        or not features
        or any(not isinstance(k, str) or not k.strip() for k in features)
        or len(set(features)) != len(features)
    ):
        raise ValueError("Liste de variables vide, invalide ou dupliquée.")
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Ligne d’apprentissage invalide.")
    x = np.asarray([_vector(features, row.get("x")) for row in rows], dtype=np.float64)
    y = np.asarray([_number(row.get("y"), "y") for row in rows], dtype=np.float64)
    if binary and set(y) != {0, 1}:
        raise ValueError("La classification exige les deux classes 0 et 1 exclusivement.")
    if not binary and np.any(y < _MINIMUM[target]):
        raise ValueError("Valeur de la cible hors limites.")

    scaler = StandardScaler()
    linear = LogisticRegression(C=0.1, max_iter=1000) if binary else Ridge(alpha=10)
    linear.fit(scaler.fit_transform(x), y)
    params = linear.get_params()
    params.pop("penalty", None)
    forest_type = RandomForestClassifier if binary else RandomForestRegressor
    forest = forest_type(
        n_estimators=96,
        max_depth=7,
        min_samples_leaf=6,
        max_features=0.75,
        random_state=24,
        n_jobs=1,
    ).fit(x, y)
    return dict(
        target=target,
        features=features.copy(),
        sklearn_version=sklearn.__version__,
        linear=dict(
            name=type(linear).__name__,
            params=params,
            mean=scaler.mean_.tolist(),
            scale=scaler.scale_.tolist(),
            coef=linear.coef_.ravel().tolist(),
            intercept=float(np.asarray(linear.intercept_).item()),
        ),
        forest=dict(
            name=type(forest).__name__,
            params=forest.get_params(),
            trees=[_tree(t.tree_, binary) for t in forest.estimators_],
        ),
    )


def _leaf(tree: Data, x: list[float]) -> float:
    node = 0
    while tree["children_left"][node] != -1:
        left = x[tree["feature"][node]] <= tree["threshold"][node]
        child = tree["children_left" if left else "children_right"][node]
        if child <= node:
            raise ValueError("Arbre de décision invalide.")
        node = child
    return float(tree["value"][node])


def predict(model: dict[str, Any], x: dict[str, float]) -> dict[str, float]:
    """Score one row from a local model, including after a JSON round trip."""
    raw = _vector(model["features"], x)
    linear = model["linear"]
    columns = zip(raw, linear["mean"], linear["scale"], linear["coef"], strict=True)
    score = linear["intercept"] + math.fsum((v - m) / s * c for v, m, s, c in columns)
    trees = model["forest"]["trees"]
    rounded = np.asarray(raw, dtype=np.float32).tolist()
    forest = math.fsum(_leaf(tree, rounded) for tree in trees) / len(trees)
    if model["target"] == _BINARY:
        # The exponent is always non-positive, even well outside the training domain.
        exponential = math.exp(-abs(score))
        probability = (1.0 if score >= 0 else exponential) / (1.0 + exponential)
        return dict(linear=probability, forest=forest)
    lower = _MINIMUM[model["target"]]
    return dict(linear=max(lower, score), forest=max(lower, forest))
