"""Simulate spring monitoring on future seasons in regions left out of fitting."""

from collections import Counter
from typing import Any

import numpy as np

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import alert_models, backtest, phenology_features

Data = dict[str, Any]
YEARS = tuple(range(2019, 2026))
WEIGHT = 0.25
C = 0.1
METHODS = ("base", "calendar", "trajectory", "blend")


def _predict(keys: list[str], train: list[Data], test: list[Data]) -> tuple[list[float], Data]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    def matrix(rows: list[Data]) -> np.ndarray[Any, Any]:
        x = np.array([[r["x"][k] for k in keys] for r in rows], dtype=float)
        if not np.isfinite(x).all():
            raise ValueError("Mesures absentes ou non finies.")
        return x

    scale = StandardScaler()
    model = LogisticRegression(C=C, max_iter=1000)
    model.fit(scale.fit_transform(matrix(train)), [r["y"] for r in train])
    if model.n_iter_[0] >= model.max_iter:
        raise ValueError("Régression non convergée.")
    scores = model.predict_proba(scale.transform(matrix(test)))[:, 1].tolist()
    fit = dict(
        features=keys,
        mean=scale.mean_.tolist(),
        scale=scale.scale_.tolist(),
        coef=model.coef_[0].tolist(),
        intercept=float(model.intercept_[0]),
    )
    return scores, fit


def replay(
    crop: harvest.Crop, month: int, data: Data, region: str, year: int
) -> tuple[list[Data], Data]:
    held = set(backtest.REGIONS[region])
    candidates = data["rows"]
    ids = {r["id"] for r in candidates if r["eligible"]}
    options = backtest.Options(crop=crop, target="drop_10", features="satellite", lag=2)
    train, fold = backtest._fit_rows(options, candidates, ids, held, year, month)
    local = [r for r in candidates if r["year"] == year and r["department"] in held]
    test = [r for r in local if r["eligible"]]
    fold.update(
        region=region,
        train_years=sorted({r["year"] for r in train}),
        train_departments=sorted({r["department"] for r in train}),
        train_positives=sum(r["y"] for r in train),
        train_sha256=alert_models._digest(train),
        test_departments=[r["department"] for r in test],
        test_n=len(test),
        test_excluded=len(local) - len(test),
        test_reasons=dict(
            Counter(reason for r in local if not r["eligible"] for reason in r["reasons"])
        ),
        models={},
    )
    if not test:
        return [], fold
    if (
        len(fold["train_years"]) < 3
        or len(train) < alert_models.MIN_TRAIN
        or {r["y"] for r in train} != {0, 1}
        or max(fold["train_years"]) > year - 2
        or held.intersection(fold["train_departments"])
    ):
        raise ValueError("Apprentissage insuffisant ou contaminé.")
    frequency = fold["train_positives"] / len(train)
    scores = {}
    for name, keys in phenology_features.fields(crop, month).items():
        scores[name], fold["models"][name] = _predict(keys, train, test)
    rows = []
    for i, r in enumerate(test):
        pred = {key: values[i] for key, values in scores.items()}
        pred["blend"] = WEIGHT * pred["trajectory"] + (1 - WEIGHT) * frequency
        rows.append(
            dict(
                id=r["id"],
                department=r["department"],
                year=year,
                month=month,
                region=region,
                as_of=r["as_of"],
                observed_through=r["observed_through"],
                train_n=len(train),
                last_year=fold["last_year"],
                frequency=frequency,
                series=r["series"],
                x=r["x"],
                predictions=pred,
                actual=r["y"],
                change_pct=r["outcomes"]["change_pct"],
            )
        )
    return rows, fold


def evaluate_month(crop: harvest.Crop, month: int) -> Data:
    import sklearn

    data = phenology_features.dataset(crop, month)
    rows = []
    folds = []
    for year in YEARS:
        for region in backtest.REGIONS:
            result, fold = replay(crop, month, data, region, year)
            rows.extend(result)
            folds.append(fold)
    return dict(
        crop=crop,
        month=month,
        rows=rows,
        folds=folds,
        sklearn_version=sklearn.__version__,
        sources=data["sources"],
    )
