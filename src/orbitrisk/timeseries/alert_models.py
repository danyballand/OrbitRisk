"""Out-of-sample, uncalibrated loss probabilities for independent monthly issue dates."""

import hashlib
from collections import Counter
from datetime import date, timedelta
from typing import Any

import numpy as np

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import backtest, forecast, forecast_models, training
from orbitrisk.timeseries.forecast_metrics import score

Data = dict[str, Any]
Key = tuple[str, int]
YEARS = range(2014, 2026)
MONTHS = (5, 6, 7, 8)
MIN_TRAIN = 10
WEIGHTS = {"raw": None, "balanced": "balanced_subsample"}
# Keep the two forests identical to forecast_models.fit apart from class weighting.
PARAMS = dict(
    n_estimators=96,
    max_depth=7,
    min_samples_leaf=6,
    max_features=0.75,
    random_state=24,
    n_jobs=1,
)


def _digest(obj: Any) -> str:
    return hashlib.sha256(forecast._json(obj)).hexdigest()


def _notices(rows: list[Data], month: int) -> dict[Key, str | None]:
    notices: dict[Key, str | None] = {}
    ids = set()
    for r in rows:
        year = r["year"]
        key = (r["department"], year)
        if key in notices or r["id"] in ids:
            raise ValueError("Campagne départementale dupliquée.")
        if (
            r["as_of"] != date(year, month, 1).isoformat()
            or r["observed_through"] != (date(year, month - 1, 1) - timedelta(days=1)).isoformat()
        ):
            raise ValueError("Fenêtre d’observation incompatible avec la date de prévision.")
        if r["eligible"] and r["y"] not in (0, 1):
            raise ValueError("Étiquette de baisse invalide.")
        ids.add(r["id"])
        notices[key] = r["notice"]
    return notices


def _observation(row: Data, month: int, notices: dict[Key, str | None]) -> Data:
    code, year = row["department"], row["year"]
    dates = [notices.get((code, y)) for y in range(year - 5, year + 1)]
    return dict(
        id=row["id"],
        department=code,
        year=year,
        month=month,
        as_of=row["as_of"],
        observed_through=row["observed_through"],
        actual=row["y"],
        available_on=max((d for d in dates if d), default=None),
        undated=None in dates,
        **{k: row["outcomes"][k] for k in ("change_pct", "yield_ha", "reference")},
    )


def _predict(fields: list[str], train: list[Data], test: list[Data], audit: Data) -> Data:
    """Construct X once per fold. Neither model receives dates, department codes or harvests."""
    from sklearn.ensemble import RandomForestClassifier

    def matrix(rows: list[Data]) -> np.ndarray[Any, Any]:
        values = np.asarray([[r["x"][k] for k in fields] for r in rows], dtype=np.float64)
        if not np.isfinite(values).all():
            raise ValueError("Mesure manquante ou non finie dans une ligne admissible.")
        return values

    x, query = matrix(train), matrix(test)
    labels = [r["y"] for r in train]
    actual = [r["y"] for r in test]
    predictions: Data = {}
    for method, weight in WEIGHTS.items():
        forest = RandomForestClassifier(**PARAMS, class_weight=weight).fit(x, labels)
        probabilities = forest.predict_proba(query)[:, 1].tolist()
        predictions[method] = probabilities
        audit["model_sha256"][method] = _digest(
            dict(
                features=fields,
                params=forest.get_params(),
                trees=[forecast_models._tree(tree.tree_, True) for tree in forest.estimators_],
            )
        )
        audit["scores"][method] = score("drop_10", actual, probabilities)
    return predictions


def evaluate(crop: harvest.Crop) -> Data:
    """Retain an audit for every issue date, including folds with insufficient history."""
    import sklearn

    options = backtest.Options(crop=crop, target="drop_10", features="satellite", lag=2)
    folds = []
    results = []
    base = None
    for month in MONTHS:
        # Ignore training's fixed partitions. Eligibility belongs to this month only.
        data = training.build(options.snapshot(month, 2019))
        if base is None:
            base = data
        elif any(data[k] != base[k] for k in ("features", "harvest_sha256", "environment_sha256")):
            raise ValueError("Versions ou variables incompatibles entre les dates d’alerte.")
        fields = [f["key"] for f in data["features"]]
        rows = sorted(data["rows"], key=lambda r: (r["year"], r["department"]))
        notices = _notices(rows, month)
        eligible = {r["id"] for r in rows if r["eligible"]}
        for year in YEARS:
            train, audit = backtest._fit_rows(options, rows, eligible, set(), year, month)
            campaign = [r for r in rows if r["year"] == year]
            test = [r for r in campaign if r["eligible"]]
            audit.update(
                train_positives=sum(r["y"] for r in train),
                test_n=len(test),
                test_excluded=len(campaign) - len(test),
                test_reasons=dict(Counter(k for r in campaign for k in r["reasons"])),
                test_positives=sum(r["y"] for r in test),
                train_sha256=_digest(train),
                test_x_sha256=_digest([dict(id=r["id"], x=r["x"]) for r in test]),
                model_sha256={},
                scores={},
                error=None,
            )
            folds.append(audit)
            if not test:
                audit["error"] = "Aucun cas test admissible."
            elif len({r["year"] for r in train}) < 2:
                audit["error"] = "Moins de deux campagnes d’apprentissage."
            elif len(train) < MIN_TRAIN:
                audit["error"] = "Moins de dix observations d’apprentissage."
            elif len({r["y"] for r in train}) != 2:
                audit["error"] = "Une seule classe en apprentissage."
            else:
                predictions = _predict(fields, train, test, audit)
                for i, row in enumerate(test):
                    observation = _observation(row, month, notices)
                    observation.update({key: values[i] for key, values in predictions.items()})
                    results.append(observation)
    assert base is not None
    return dict(
        crop=crop,
        rows=sorted(results, key=lambda r: (r["year"], r["month"], r["department"])),
        folds=sorted(folds, key=lambda f: (f["year"], f["month"])),
        sources=base["sources"],
        features=base["features"],
        environment_sha256=base["environment_sha256"],
        harvest_sha256=base["harvest_sha256"],
        sklearn_version=sklearn.__version__,
        policy=dict(
            target=options.target,
            features=options.features,
            lag=options.lag,
            min_train=MIN_TRAIN,
            min_campaigns=2,
            params=PARAMS.copy(),
            class_weight=WEIGHTS.copy(),
            gap_months=1,
            verified_historical_availability=False,
            available_on="Dernière date connue parmi les six récoltes nécessaires à la cible.",
            undated="Au moins une des six dates est inconnue.",
        ),
    )
