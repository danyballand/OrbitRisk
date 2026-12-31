"""Refit each expanding window with the entire target region held out.

Each region needs its own series of historical forecasts. Filtering national
predictions after the fact would leave that region in the calibration models.
"""

from typing import Any

import numpy as np

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import alert_models as model
from orbitrisk.timeseries import backtest, forecast_models, training
from orbitrisk.timeseries.alerts import TEST_YEARS
from orbitrisk.timeseries.forest_contributions import explain

Data = dict[str, Any]
REGION_NAMES = {
    "11": "Île-de-France",
    "24": "Centre-Val de Loire",
    "27": "Bourgogne-Franche-Comté",
    "28": "Normandie",
    "32": "Hauts-de-France",
    "44": "Grand Est",
    "52": "Pays de la Loire",
    "53": "Bretagne",
    "75": "Nouvelle-Aquitaine",
    "76": "Occitanie",
    "84": "Auvergne-Rhône-Alpes",
    "93": "Provence-Alpes-Côte d’Azur",
    "94": "Corse",
}


def _matrix(rows: list[Data], fields: list[str]) -> np.ndarray[Any, Any]:
    x = np.asarray([[r["x"][k] for k in fields] for r in rows], dtype=np.float64)
    if not np.isfinite(x).all():
        raise ValueError("Mesures manquantes ou non finies.")
    return x


def _fit(
    fields: list[str], train: list[Data], history: list[Data], test: list[Data], audit: Data
) -> None:
    from sklearn.ensemble import RandomForestClassifier

    forest = RandomForestClassifier(**model.PARAMS, class_weight=model.WEIGHTS["balanced"]).fit(
        _matrix(train, fields), [r["y"] for r in train]
    )
    audit["model_sha256"] = model._digest(
        dict(
            features=fields,
            params=forest.get_params(),
            trees=[forecast_models._tree(t.tree_, True) for t in forest.estimators_],
        )
    )
    if history:
        scores = forest.predict_proba(_matrix(history, fields))[:, 1]
        for r, score in zip(history, scores.tolist(), strict=True):
            r["balanced"] = score
    if test:
        query = _matrix(test, fields)
        raw = forest.predict_proba(query)[:, 1]
        base, effects = explain(forest, query)
        if not np.allclose(base + effects.sum(axis=1), raw, rtol=0, atol=1e-10):
            raise ValueError("La décomposition ne restitue pas le score brut.")
        for row, score, parts in zip(test, raw.tolist(), effects.tolist(), strict=True):
            row.update(
                balanced=score,
                base=base,
                contributions=dict(zip(fields, parts, strict=True)),
                train_n=audit["train_n"],
                last_year=audit["last_year"],
            )


def replay_region(options: backtest.Options, data: Data, month: int, region: str) -> Data:
    """Generate time-forward scores inside (test) and outside (calibration) a region."""
    held = set(backtest.REGIONS[region])
    fields = [f["key"] for f in data["features"]]
    rows = sorted(data["rows"], key=lambda r: (r["year"], r["department"]))
    notices = model._notices(rows, month)
    eligible = {r["id"] for r in rows if r["eligible"]}
    history: list[Data] = []
    tests: list[Data] = []
    folds = []
    for year in model.YEARS:
        train, audit = backtest._fit_rows(options, rows, eligible, held, year, month)
        cohort = [r for r in rows if r["year"] == year and r["eligible"]]
        outside = []
        test = []
        for r in cohort:
            if r["department"] in held:
                if year in TEST_YEARS:
                    test.append(
                        dict(model._observation(r, month, notices), x=r["x"], region=region)
                    )
            elif year <= max(TEST_YEARS) - options.lag:
                outside.append(
                    dict(model._observation(r, month, notices), x=r["x"], held_out=region)
                )

        audit.update(
            region=region,
            train_positives=sum(r["y"] for r in train),
            train_departments=sorted({r["department"] for r in train}),
            train_sha256=model._digest(train),
            test_departments=[r["department"] for r in test],
            history_n=len(outside),
            test_n=len(test),
            model_sha256=None,
            error=None,
        )
        folds.append(audit)
        if len(train) < model.MIN_TRAIN or len({r["year"] for r in train}) < 2:
            audit["error"] = "Historique insuffisant."
        elif len({r["y"] for r in train}) != 2:
            audit["error"] = "Une seule classe en apprentissage."
        elif outside or test:
            _fit(fields, train, outside, test, audit)
            for record in outside:
                record.pop("x")
            history.extend(outside)
            tests.extend(test)
    return dict(region=region, month=month, history=history, rows=tests, folds=folds)


def evaluate_month(crop: harvest.Crop, month: int) -> Data:
    import sklearn

    if month not in model.MONTHS:
        raise ValueError("Échéance inconnue.")
    options = backtest.Options(crop=crop, target="drop_10", features="satellite", lag=2)
    data = training.build(options.snapshot(month, 2019))
    return dict(
        crop=crop,
        month=month,
        regions=[replay_region(options, data, month, r) for r in REGION_NAMES],
        features=data["features"],
        sources=data["sources"],
        harvest_sha256=data["harvest_sha256"],
        environment_sha256=data["environment_sha256"],
        sklearn_version=sklearn.__version__,
    )
