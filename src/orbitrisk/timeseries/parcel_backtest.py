"""Paired July hindcasts of departmental yield losses on the parcel pilot.

Read May MODIS independently of the standard satellite feature pack: neither
April coverage nor a second vegetation variable should decide this cohort.
The dates of the RPG releases and retrospective edits are not reconstructed.
"""

import hashlib
from collections import Counter
from datetime import date
from typing import Any, Final

from orbitrisk.catalog import harvest
from orbitrisk.catalog import training as catalog
from orbitrisk.catalog.parcel_sites import YEARS
from orbitrisk.timeseries import backtest, forecast, training
from orbitrisk.timeseries.forecast_metrics import score

Data = dict[str, Any]
TARGET: Final = "drop_10"
MONTH = 7
FIRST_TEST = 2021
MIN_TRAIN = 10
EXTRA = {
    "weather": None,
    "department": "department_ndvi",
    "local": "local_ndvi",
    "crop": "crop_ndvi",
}


def _digest(obj: Any) -> str:
    return hashlib.sha256(forecast._json(obj)).hexdigest()


def _scenes(sites: list[Data]) -> dict[str, dict[int, Data]]:
    result: dict[str, dict[int, Data]] = {}
    for site in sites:
        code = site["department"]
        if code not in harvest.DEPARTMENTS or code in result:
            raise ValueError("Département de site inconnu ou répété.")
        result[code] = {}
        for scene in site["scenes"]:
            year = scene["year"]
            if type(year) is not int or year not in YEARS or year in result[code]:
                raise ValueError("Année de scène invalide ou répétée.")
            if scene["eligible"]:
                stamp = date.fromisoformat(scene["date"])
                if (stamp.year, stamp.month) != (year, 5):
                    raise ValueError("La scène doit provenir du mois de mai de la campagne.")
                for key in ("ndvi", "crop_ndvi"):
                    value = scene[key]
                    if value is not None and (
                        type(value) not in (int, float) or not -1 <= value <= 1
                    ):
                        raise ValueError("NDVI Sentinel-2 invalide.")
            result[code][year] = scene
    return result


def _panel(
    scenes: dict[str, dict[int, Data]], rows: list[Data], archive: catalog.Archive
) -> tuple[dict[str, Data], list[Data]]:
    by_key = {(r["department"], r["year"]): r for r in rows}
    if len(by_key) != len(rows) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Campagne départementale dupliquée.")
    common = {}
    excluded = []
    for year in YEARS:
        for code in sorted(scenes):
            row = by_key.get((code, year))
            scene = scenes[code].get(year)
            modis = archive.tables["ndvi"][code, year, 5]
            reasons = []
            if not row:
                reasons.append("harvest")
            elif not row["eligible"]:
                reasons.extend(row["reasons"] or ["harvest"])
            if not training._valid("ndvi", modis):
                reasons.append("modis")
            if not scene or not scene["eligible"]:
                reasons.append("sentinel")
            elif scene["ndvi"] is None or scene["crop_ndvi"] is None:
                reasons.append("ndvi_missing")
            if reasons:
                excluded.append(dict(year=year, department=code, reasons=reasons))
                continue
            assert row and scene
            if row["as_of"] != f"{year}-07-01" or row["observed_through"] != f"{year}-05-31":
                raise ValueError("Fenêtre météorologique incompatible.")
            common[row["id"]] = dict(
                department_ndvi=modis["ndvi"],
                local_ndvi=scene["ndvi"],
                crop_ndvi=scene["crop_ndvi"],
            )
    return common, excluded


def _scores(rows: list[Data]) -> Data:
    actual = [r["actual"] for r in rows]
    return {
        method: score(
            TARGET,
            actual,
            [r["department_ndvi" if method == "department" else method] for r in rows],
        )
        for method in ("baseline", *EXTRA)
    }


def run(crop: harvest.Crop, sites: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Compare four forests using the same ordered training and test cohorts per year."""
    if crop not in ("wheat", "wine") or not sites:
        return None
    scenes = _scenes(sites)
    options = backtest.Options(
        crop=crop, target=TARGET, test_from=FIRST_TEST, lag=2, features="weather"
    )
    data = training.build(options.snapshot(MONTH, FIRST_TEST))
    archive = catalog.load()
    if data["environment_sha256"] != archive.version:
        raise ValueError("Éditions météo et MODIS incompatibles.")
    weather = [f["key"] for f in data["features"]]
    # Keep older notices to check every harvest in each five-year reference.
    rows = sorted(
        (r for r in data["rows"] if r["department"] in scenes),
        key=lambda r: (r["year"], r["department"]),
    )
    common, excluded = _panel(scenes, rows, archive)
    methods = {method: weather + ([extra] if extra else []) for method, extra in EXTRA.items()}

    def inputs(row: Data, extra: str | None) -> Data:
        x = {k: row["x"][k] for k in weather}
        if extra:
            x[extra] = common[row["id"]][extra]
        return x

    forecasts = []
    folds = []
    annual = {}
    version = None
    for year in range(FIRST_TEST, YEARS[-1] + 1):
        train, audit = backtest._fit_rows(options, rows, set(common), set(), year, MONTH)
        test = [r for r in rows if r["year"] == year and r["id"] in common]
        audit["history_only"] = sum(r["year"] < YEARS[0] for r in rows)
        audit["unpaired"] -= audit["history_only"]
        audit.update(
            train_ids=[r["id"] for r in train],
            train_positives=sum(r["y"] for r in train),
            test_ids=[r["id"] for r in test],
            test_n=len(test),
            paired_n=0,
            models={},
            error=None,
        )
        folds.append(audit)
        if not test:
            audit["error"] = "Aucun département apparié."
            continue
        if len(train) < MIN_TRAIN:
            audit["error"] = "Moins de dix observations d’apprentissage."
            continue
        batch = [dict(year=year, department=r["department"], actual=r["y"]) for r in test]
        try:
            for method, extra in EXTRA.items():
                sample = [dict(r, x=inputs(r, extra)) for r in train]
                model = forecast._fit(options.snapshot(MONTH, year), methods[method], sample)
                version = model["sklearn_version"]
                points = [inputs(r, extra) for r in test]
                audit["models"][method] = dict(
                    train_sha256=model["train_sha256"],
                    model_sha256=_digest(model),
                    test_x_sha256=_digest(points),
                    outside_n=sum(bool(forecast._outside(model, x)) for x in points),
                )
                for result, x in zip(batch, points, strict=True):
                    output = forecast.predict(model, result["department"], x)
                    if method == "weather":
                        result["baseline"] = output["baseline"]
                    result["department_ndvi" if method == "department" else method] = output[
                        "forest"
                    ]
        except forecast.InsufficientData as exc:
            audit["error"] = str(exc)
            continue
        audit["paired_n"] = len(batch)
        forecasts.extend(batch)
        annual[str(year)] = _scores(batch)
    if not forecasts:
        return None
    return dict(
        years=sorted({r["year"] for r in forecasts}),
        n=len(forecasts),
        positives=sum(r["actual"] for r in forecasts),
        scores=_scores(forecasts),
        annual=annual,
        rows=forecasts,
        folds=folds,
        excluded=excluded,
        exclusions=dict(Counter(reason for r in excluded for reason in r["reasons"])),
        features=methods,
        crop=crop,
        target=TARGET,
        lag=options.lag,
        as_of=MONTH,
        min_train=MIN_TRAIN,
        reference=forecast.REFERENCES[TARGET],
        harvest_sha256=data["harvest_sha256"],
        environment_sha256=archive.version,
        ndvi_sha256=_digest(common),
        sklearn_version=version,
        verified_historical_availability=False,
        limitations=(
            "Risque départemental sur des sites pilotes sélectionnés. Une scène locale en mai "
            "et une moyenne MODIS mensuelle peuvent couvrir des jours et des surfaces différents. "
            "Les déclarations RPG de la campagne sont utilisées rétrospectivement. Leur "
            "disponibilité au 1er juillet et celle des versions révisées ne sont pas établies."
        ),
    )
