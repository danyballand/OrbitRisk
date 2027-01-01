"""Fit five yield-loss estimators within a single pre-filtered regional holdout.

The caller supplies only the eligible training rows and unlabelled test features.
Inner time splits restrict years further but use the outer fold's data editions.
"""

from typing import Any

import numpy as np
from scipy.optimize import brentq
from scipy.special import expit, logit

from orbitrisk.timeseries import dated, phenology_models

METHODS = ("frequency", "logistic", "calibrated", "trees", "boosting")
MIN_CASES = 30
MIN_YEARS = 2
PENALTY = 4.0
TREE_PARAMS = dict(
    n_estimators=48, max_depth=5, min_samples_leaf=4, max_features="sqrt", random_state=48, n_jobs=1
)
BOOST_PARAMS = dict(
    n_estimators=32, max_depth=2, min_samples_leaf=4, learning_rate=0.05, random_state=48
)

Array = np.ndarray[Any, Any]
Data = dict[str, Any]


def _matrix(rows: list[list[float]]) -> Array:
    a = np.asarray(rows)
    if a.ndim != 2 or not a.size or a.dtype.kind not in "iuf":
        raise ValueError("Matrice de mesures numériques non vide attendue.")
    a = a.astype(float, copy=False)
    if not np.all(np.abs(a) <= np.finfo(np.float32).max):
        raise ValueError("Mesures non finies ou hors limites pour les arbres.")
    return a


def _inputs(
    x: list[list[float]], y: list[int], test: list[list[float]]
) -> tuple[Array, Array, Array]:
    train, target = _matrix(x), _matrix(test)
    if train.shape[1] != target.shape[1] or len(x) != len(y):
        raise ValueError("Dimensions incompatibles pour l’apprentissage et le test.")
    if any(type(v) is not int for v in y) or set(y) != {0, 1}:
        raise ValueError("Les classes 0 et 1 sont toutes deux requises.")
    return train, np.asarray(y), target


def _logits(x: Array, y: Array, test: Array) -> Array:
    """Refit both scaling and coefficients for each chronological split."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scale = StandardScaler()
    model = LogisticRegression(C=phenology_models.C, max_iter=1000)
    model.fit(scale.fit_transform(x), y)
    if model.n_iter_[0] >= model.max_iter:
        raise ValueError("Régression non convergée.")
    return np.asarray(model.decision_function(scale.transform(test)))


def logistic(x: list[list[float]], y: list[int], test: list[list[float]]) -> list[float]:
    """Same standardized logistic model for a restricted set of predictors."""
    return [float(p) for p in expit(_logits(*_inputs(x, y, test)))]


def _coefficients(base: Array, delta: Array, actual: Array) -> tuple[float, float]:
    """Penalized log loss for logit(q) = base + offset + weight * delta.

    For each weight, solve exactly for the intercept. The resulting profile
    is convex, so its derivative selects either a boundary or the unique root.
    """

    def offset(weight: float) -> float:
        z = base + weight * delta

        def gradient(b: float) -> float:
            return float((expit(z + b) - actual).sum()) + PENALTY * b

        bound = len(actual) / PENALTY
        return float(brentq(gradient, -bound, bound))

    def derivative(w: float) -> float:
        errors = expit(base + offset(w) + w * delta) - actual
        return float(errors @ delta) + PENALTY * w

    if derivative(0) >= 0:
        weight = 0.0
    elif derivative(1) <= 0:
        weight = 1.0
    else:
        weight = float(brentq(derivative, 0, 1))
    return offset(weight), weight


def _calibration(x: Array, y: Array, years: Array) -> Data:
    origins = []
    logits, priors, outcomes = [], [], []
    for year in sorted(set(years.tolist())):
        train = years <= year - 2
        train_years = sorted(set(years[train].tolist()))
        labels = y[train]
        if len(labels) < dated.MIN_TRAIN or len(train_years) < 2 or len(set(labels)) < 2:
            continue
        validation = years == year
        z = _logits(x[train], labels, x[validation])
        prior = float(labels.mean())
        logits.append(z)
        priors.append(np.full(len(z), logit(prior)))
        outcomes.append(y[validation])
        origins.append(
            dict(
                year=year,
                train_years=train_years,
                train_n=len(labels),
                frequency=prior,
                n=len(z),
                positives=int(y[validation].sum()),
                mean_logistic=float(expit(z).mean()),
            )
        )
    n = sum(len(v) for v in outcomes)
    positives = sum(int(v.sum()) for v in outcomes)
    reason = None
    if n < MIN_CASES or len(origins) < MIN_YEARS or positives in (0, n):
        reason = "Validation temporelle insuffisante. Repli sur la fréquence historique."
        offset = weight = None
    else:
        base = np.concatenate(priors)
        offset, weight = _coefficients(
            base, np.concatenate(logits) - base, np.concatenate(outcomes)
        )
    return dict(
        calibrated=reason is None,
        calibration_reason=reason,
        calibration_n=n,
        calibration_positives=positives,
        calibration_folds=origins,
        offset=offset,
        weight=weight,
        min_cases=MIN_CASES,
        min_years=MIN_YEARS,
        penalty=PENALTY,
    )


def fit_predict(
    x: list[list[float]], y: list[int], years: list[int], test: list[list[float]]
) -> tuple[list[dict[str, float]], Data]:
    """Return one probability vector per test row, in input order, and the fit audit."""
    import sklearn
    from sklearn.ensemble import ExtraTreesClassifier, GradientBoostingClassifier

    train, labels, target = _inputs(x, y, test)
    if len(years) != len(y) or any(type(t) is not int or not 1 <= t <= 9999 for t in years):
        raise ValueError("Années de récolte invalides.")
    if len(y) < dated.MIN_TRAIN or len(set(years)) < 2:
        raise ValueError("Historique insuffisant pour entraîner les modèles.")

    audit = _calibration(train, labels, np.asarray(years))
    frequency = float(labels.mean())
    raw = _logits(train, labels, target)
    if audit["calibrated"]:
        base = logit(frequency)
        calibrated = expit(base + audit["offset"] + audit["weight"] * (raw - base))
    else:
        calibrated = np.full(len(test), frequency)

    trees = ExtraTreesClassifier(**TREE_PARAMS).fit(train, labels)
    boosting = GradientBoostingClassifier(**BOOST_PARAMS).fit(train, labels)
    probabilities = np.column_stack(
        (
            np.full(len(test), frequency),
            expit(raw),
            calibrated,
            trees.predict_proba(target)[:, 1],
            boosting.predict_proba(target)[:, 1],
        )
    )
    if not np.all((probabilities >= 0) & (probabilities <= 1)):
        raise ValueError("Probabilités non finies ou hors limites.")
    return [dict(zip(METHODS, row, strict=True)) for row in probabilities.tolist()], audit | dict(
        sklearn=sklearn.__version__,
        frequency=frequency,
        C=phenology_models.C,
        trees=TREE_PARAMS.copy(),
        boosting=BOOST_PARAMS.copy(),
    )
