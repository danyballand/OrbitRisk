"""Refit the dated wine-calendar cohorts and probe the fitted models on held-out inputs.

The input contains past training labels only. Scores and thresholds are evaluated
downstream, after all forecasts and median substitutions have been frozen.
"""

from datetime import date, timedelta
from math import isfinite
from statistics import median
from typing import Any

import numpy as np

from orbitrisk.timeseries import alert_models, coverage, dated, fields, phenology_models, spring
from orbitrisk.timeseries.wine_calendar import HORIZONS

Data = dict[str, Any]
METHODS = ("frequency", "logit", "forest", "boost")
GROUPS = {
    "temperature": ("temp_c",),
    "rain": ("rain_mm",),
    "frost": ("frost_days",),
    "heat": ("hot_days", "hot_spell"),
    "vegetation": ("ndvi", "mean_ndvi"),
    "moisture": ("ndmi", "mean_ndmi"),
}
FOREST = dict(
    n_estimators=64,
    max_depth=4,
    min_samples_leaf=0.05,
    max_features="sqrt",
    n_jobs=1,
    random_state=39,
)
BOOST = dict(
    n_estimators=32,
    max_depth=2,
    min_samples_leaf=0.05,
    learning_rate=0.05,
    random_state=39,
)


def _features(panel: str, horizon: int) -> list[str]:
    if panel not in ("weather", "satellite") or type(horizon) is not int or horizon not in HORIZONS:
        raise ValueError("Échéance ou échantillon de prévision inconnu.")
    # Keep phase 38's column order, including both last-month indices before their means.
    keys = list(spring.WEATHER)
    if panel == "satellite":
        keys.extend(dated.INDICES)
        if horizon > HORIZONS[0]:
            keys.extend("mean_" + k for k in dated.INDICES)
    return keys


def groups(panel: str, horizon: int) -> dict[str, tuple[str, ...]]:
    keys = _features(panel, horizon)
    return {
        name: tuple(k for k in members if k in keys)
        for name, members in GROUPS.items()
        if members[0] in keys
    }


def _validate(fold: Data, panel: str, keys: list[str]) -> None:
    if fold.get("reason", True) is not None or not fold.get("test") or not fold.get("train"):
        raise ValueError("La comparaison exige un ajustement admissible.")
    cutoff = date.fromisoformat(fold.get("as_of") or "")
    region = fold.get("region")
    if (
        cutoff.year not in coverage.YEARS
        or cutoff.day != 1
        or cutoff.month != fold["horizon"]
        or region not in fields.REGIONS.values()
    ):
        raise ValueError("Date ou région de prévision incompatible.")
    first_year = dated.START if panel == "satellite" else coverage.START
    seen = set()
    for part in ("train", "test"):
        train = part == "train"
        for row in fold[part]:
            code, y = row.get("department"), row.get("year")
            if (
                code not in fields.REGIONS
                or (fields.REGIONS[code] == region) == train
                or type(y) is not int
                or (code, y) in seen
                or (train and not first_year <= y <= cutoff.year - 2)
                or (not train and y != cutoff.year)
                or not row.get("station")
            ):
                raise ValueError("Région, station ou campagne incompatible ou dupliquée.")
            seen.add((code, y))
            if train and (type(row.get("y")) is not int or row["y"] not in (0, 1)):
                raise ValueError("Étiquette d’apprentissage invalide.")
            end = date(y, cutoff.month - 1, 1) - timedelta(days=1)
            if not dated.known(row.get("available"), end, cutoff):
                raise ValueError("Édition indisponible avant la prévision.")
            x = row.get("x")
            if (
                not isinstance(x, dict)
                or x.keys() != set(keys)
                or any(type(v) not in (int, float) or not isfinite(v) for v in x.values())
                or x["rain_mm"] < 0
                or x["frost_days"] < 0
                or not 0 <= x["hot_spell"] <= x["hot_days"]
                or any(abs(x[k]) > 1 for k in keys if k not in spring.WEATHER)
            ):
                raise ValueError("Variables inattendues, absentes ou hors limites.")
            if panel == "satellite":
                months = row.get("months")
                if (
                    type(row.get("mask_year")) is not int
                    or row["mask_year"] != y - 2
                    or not isinstance(months, list)
                    or not months
                    or any(type(m) is not int or m < 3 for m in months)
                    or sorted(set(months)) != months
                    or months[-1] != cutoff.month - 2
                ):
                    raise ValueError("Millésime du masque ou mois satellite incompatible.")
    sample = fold["train"]
    years = sorted({r["year"] for r in sample})
    if (
        len(sample) < dated.MIN_TRAIN
        or len(years) < 2
        or {r["y"] for r in sample} != {0, 1}
        or fold.get("train_n") != len(sample)
        or fold.get("train_years") != years
        or fold.get("last_year") != years[-1]
    ):
        raise ValueError("Apprentissage insuffisant ou effectifs incohérents.")


def fit(fold: Data, panel: str) -> tuple[list[Data], Data]:
    """One fit per method and one prediction batch for all the group replacements."""
    import sklearn
    from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier

    h = fold["horizon"]
    keys = _features(panel, h)
    _validate(fold, panel, keys)
    train, test = fold["train"], fold["test"]
    labels = [r["y"] for r in train]
    frequency = sum(labels) / len(labels)
    reference = {
        group: {k: median(r["x"][k] for r in train) for k in members}
        for group, members in groups(panel, h).items()
    }
    # Keep the substitutions separate. The effects are sensitivities, not additive shares.
    queries = [
        dict(x=r["x"] | replacement) for replacement in ({}, *reference.values()) for r in test
    ]
    scores: dict[str, list[float]] = {}
    scores["logit"], logit = phenology_models._predict(keys, train, queries)
    models = {
        "forest": RandomForestClassifier(**FOREST),
        "boost": GradientBoostingClassifier(**BOOST),
    }
    x = np.asarray([[r["x"][k] for k in keys] for r in train], dtype=np.float64)
    query = np.asarray([[r["x"][k] for k in keys] for r in queries], dtype=np.float64)
    for name, model in models.items():
        scores[name] = model.fit(x, labels).predict_proba(query)[:, 1].tolist()
    if any(not 0 <= p <= 1 for values in scores.values() for p in values):
        raise ValueError("Probabilité hors limites.")
    info = {k: fold[k] for k in ("as_of", "horizon", "region", "train_n", "last_year")}
    predictions = []
    for i, r in enumerate(test):
        probabilities = dict(
            frequency=frequency, **{name: values[i] for name, values in scores.items()}
        )
        effects = {
            name: {
                group: values[i] - values[j * len(test) + i] for j, group in enumerate(reference, 1)
            }
            for name, values in scores.items()
        }
        predictions.append(
            dict(
                **info,
                department=r["department"],
                year=r["year"],
                station=r["station"],
                x=r["x"].copy(),
                probabilities=probabilities,
                effects=effects,
                reference=reference,
            )
        )
    audit = dict(
        **info,
        panel=panel,
        train_years=fold["train_years"],
        train_positives=sum(labels),
        frequency=frequency,
        train_sha256=alert_models._digest(train),
        test_departments=[r["department"] for r in test],
        reference=reference,
        features=keys,
        sklearn=sklearn.__version__,
        numpy=np.__version__,
        models=dict(
            logit=logit | dict(C=phenology_models.C, max_iter=1000),
            **{name: model.get_params() for name, model in models.items()},
        ),
    )
    return predictions, audit
