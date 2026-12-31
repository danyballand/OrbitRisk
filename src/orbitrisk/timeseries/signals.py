"""Evaluate paired forecasts without changing the training or test samples by method."""

from datetime import date, timedelta
from typing import Any

from orbitrisk.timeseries import alert_models, backtest, signal_features, signal_models
from orbitrisk.timeseries.forecast_metrics import score
from orbitrisk.timeseries.reliability_models import REGION_NAMES

Data = dict[str, Any]
ALGORITHMS = ("forest", "logit")
VERSIONS = (
    "sklearn_version",
    "environment_sha256",
    "harvest_sha256",
    "daily_sha256",
    "water_sha256",
)


def scores(rows: list[Data], methods: list[str]) -> Data:
    if not rows:
        return {}
    labels = [r["actual"] for r in rows]
    results: Data = {}
    frequency = score("drop_10", labels, [r["frequency"] for r in rows])
    for algorithm in ALGORITHMS:
        group: Data = {"frequency": frequency.copy()}
        for method in methods:
            predictions = [r["predictions"][algorithm][method] for r in rows]
            group[method] = score("drop_10", labels, predictions)
        base = group[methods[0]]["brier"]
        for metrics in group.values():
            metrics["gain"] = base - metrics["brier"]
        results[algorithm] = group
    return results


def _summary(rows: list[Data], methods: list[str], month: int) -> Data:
    years = sorted({r["year"] for r in rows})
    regions = sorted({r["region"] for r in rows})
    annual = {str(y): scores([r for r in rows if r["year"] == y], methods) for y in years}
    without = {
        str(y): scores([r for r in rows if r["year"] != y], methods)
        for y in years
        if len(years) > 1
    }
    regional = {key: scores([r for r in rows if r["region"] == key], methods) for key in regions}
    stability: Data = {}
    if years:
        for alg in ALGORITHMS:
            stability[alg] = {}
            for method in methods[1:]:
                gains = [group[alg][method]["gain"] for group in without.values()]
                stability[alg][method] = dict(
                    years_better=sum(group[alg][method]["gain"] > 0 for group in annual.values()),
                    years=len(years),
                    min_without_year=min(gains, default=None),
                    max_without_year=max(gains, default=None),
                    regions_better=sum(
                        group[alg][method]["gain"] > 0 for group in regional.values()
                    ),
                    regions=len(regions),
                )
    return dict(
        month=month,
        scores=scores(rows, methods),
        annual=annual,
        regional=regional,
        without_year=without,
        stability=stability,
    )


def _panel(panel: str, inputs: list[Data]) -> Data:
    fields = signal_features.PANELS[panel]
    methods = list(fields)
    periods, summary = [], []
    for batch in inputs:
        month = batch["month"]
        rows = batch["panels"][panel]
        seen = set()
        for row in rows:
            year, code = row["year"], row["department"]
            end = date(year, month - 1, 1) - timedelta(days=1)
            if (
                (code, year) in seen
                or year not in signal_models.YEARS
                or row["month"] != month
                or row["as_of"] != date(year, month, 1).isoformat()
                or row["observed_through"] != end.isoformat()
                or row["last_year"] > year - 2
                or code not in backtest.REGIONS[row["region"]]
                or row["x"].keys() != set(fields[methods[-1]])
                or any(row["predictions"][k].keys() != fields.keys() for k in ALGORITHMS)
            ):
                raise ValueError("Prévisions non appariées, dupliquées ou hors période.")
            seen.add((code, year))
        for year in signal_models.YEARS:
            periods.append(
                dict(
                    year=year,
                    month=month,
                    observed_through=(date(year, month - 1, 1) - timedelta(days=1)).isoformat(),
                    rows=sorted(
                        (r for r in rows if r["year"] == year), key=lambda r: r["department"]
                    ),
                )
            )
        summary.append(_summary(rows, methods, month))
    return dict(
        key=panel,
        fields=fields,
        methods=methods,
        summary=summary,
        periods=sorted(periods, key=lambda p: (p["year"], p["month"])),
    )


def evaluate(inputs: list[Data]) -> Data:
    batches = sorted(inputs, key=lambda item: item["month"])
    if tuple(b["month"] for b in batches) != alert_models.MONTHS:
        raise ValueError("Échéances manquantes ou dupliquées.")
    first = batches[0]
    for b in batches:
        if b["panels"].keys() != first["panels"].keys() or any(
            b[k] != first[k] for k in ("crop", "sources", *VERSIONS)
        ):
            raise ValueError("Versions de simulation incompatibles.")
        for fold in b["folds"]:
            held = set(backtest.REGIONS[fold["region"]])
            if (
                held.intersection(fold["train_departments"])
                or not held.issuperset(fold["test_departments"])
                or any(y > fold["year"] - 2 for y in fold["train_years"])
            ):
                raise ValueError("Contamination régionale ou temporelle.")
    return dict(
        schema=1,
        crop=first["crop"],
        years=list(signal_models.YEARS),
        months=list(alert_models.MONTHS),
        regions=REGION_NAMES,
        features=signal_features.FEATURES,
        panels=[_panel(key, batches) for key in first["panels"]],
        policy=dict(
            target="drop_10",
            gap_months=1,
            lag=2,
            verified_historical_availability=False,
            ndvi_history="Même mois des cinq dernières années, au moins trois paires valides.",
            water_history="Même mois sur les cinq années précédentes, cinq mesures requises.",
            frost_start=3,
            algorithms=list(ALGORITHMS),
            fixed_threshold=0.5,
            metric="Brier",
            gain="Brier de la référence du panel moins celui de la méthode.",
            train_min=alert_models.MIN_TRAIN,
            years_min=2,
            forest=alert_models.PARAMS,
            logit=dict(C=0.1, max_iter=1000, scaler="StandardScaler"),
            comparison="Même région exclue, mêmes cas et même échéance au sein de chaque panel.",
        ),
        **{k: first[k] for k in VERSIONS},
    )
