"""Chronological leave-one-region-out experiments with aligned feature groups."""

from collections import Counter
from typing import Any

from orbitrisk.catalog import daily_signals, harvest, soil_water
from orbitrisk.timeseries import alert_models, backtest, forecast_models, signal_features

Data = dict[str, Any]
YEARS = (2022, 2023, 2024, 2025)


def _simulate(
    train: list[Data], test: list[Data], fields: dict[str, list[str]], audit: Data
) -> list[Data]:
    frequency = audit["train_positives"] / len(train)
    rows = [
        dict(
            id=r["id"],
            department=r["department"],
            year=r["year"],
            month=audit["month"],
            region=audit["region"],
            as_of=r["as_of"],
            observed_through=r["observed_through"],
            train_n=len(train),
            last_year=audit["last_year"],
            frequency=frequency,
            site=r["site"] if audit["panel"] == "pilot" else None,
            lat=r["lat"],
            lon=r["lon"],
            ndvi_years=" ".join(map(str, r["ndvi_years"])),
            x=r["x"],
            predictions=dict(forest={}, logit={}),
        )
        for r in test
    ]
    for method, keys in fields.items():
        fitted = forecast_models.fit("drop_10", keys, train)
        audit["models"][method] = alert_models._digest(fitted)
        for row in rows:
            scores = forecast_models.predict(fitted, row["x"])
            row["predictions"]["forest"][method] = scores["forest"]
            row["predictions"]["logit"][method] = scores["linear"]
    for row, observation in zip(rows, test, strict=True):
        row.update(actual=observation["y"], change_pct=observation["outcomes"]["change_pct"])
    return rows


def replay(
    crop: harvest.Crop,
    month: int,
    data: Data,
    panel: str,
    region: str,
    year: int,
    *,
    validation: bool = False,
) -> tuple[list[Data], Data]:
    """Keep the outer region out of fitting and, for selection, out of validation too."""
    options = backtest.Options(crop=crop, target="drop_10", features="satellite", lag=2)
    held = set(backtest.REGIONS[region])
    candidates = data["rows"]
    if panel == "pilot":
        candidates = [dict(r, x={**r["x"], **r["parcel"]}) if r["pilot"] else r for r in candidates]
    ids = {r["id"] for r in candidates if r["eligible"] and (panel == "country" or r["pilot"])}
    train, audit = backtest._fit_rows(options, candidates, ids, held, year, month)
    cohort = [
        r for r in candidates if r["year"] == year and (r["department"] in held) != validation
    ]
    test = [r for r in cohort if r["id"] in ids]
    reasons = Counter(
        reason for r in cohort if r["id"] not in ids for reason in (r["reasons"] or ["parcel"])
    )
    audit.update(
        panel=panel,
        region=region,
        train_positives=sum(r["y"] for r in train),
        train_sha256=alert_models._digest(train),
        train_departments=sorted({r["department"] for r in train}),
        train_years=sorted({r["year"] for r in train}),
        test_departments=[r["department"] for r in test],
        test_n=len(test),
        test_excluded=len(cohort) - len(test),
        test_reasons=dict(reasons),
        models={},
        error=None,
    )
    if not test:
        audit["error"] = "Aucun cas test admissible."
    elif len(train) < alert_models.MIN_TRAIN or len(audit["train_years"]) < 2:
        audit["error"] = "Historique insuffisant hors région."
    elif len({r["y"] for r in train}) != 2:
        audit["error"] = "Une seule classe hors région."
    else:
        return _simulate(train, test, signal_features.PANELS[panel], audit), audit
    return [], audit


def evaluate_month(crop: harvest.Crop, month: int) -> Data:
    import sklearn

    data = signal_features.dataset(crop, month)
    panels = {}
    folds = []
    for panel in signal_features.PANELS:
        if panel == "pilot" and crop not in ("wheat", "wine"):
            continue
        predictions = []
        for year in YEARS:
            for region in backtest.REGIONS:
                rows, audit = replay(crop, month, data, panel, region, year)
                predictions.extend(rows)
                folds.append(audit)
        panels[panel] = predictions
    return dict(
        crop=crop,
        month=month,
        panels=panels,
        folds=folds,
        sources=data["sources"],
        sklearn_version=sklearn.__version__,
        environment_sha256=data["environment_sha256"],
        harvest_sha256=data["harvest_sha256"],
        daily_sha256=daily_signals.load()["version"],
        water_sha256=soil_water.load()["version"],
    )
