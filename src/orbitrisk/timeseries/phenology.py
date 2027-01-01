"""Paired risk scores and a fixed inspection budget, chosen before scoring outcomes."""

from collections import defaultdict
from datetime import date, timedelta
from math import comb, fsum
from typing import Any

from orbitrisk.timeseries import backtest, phenology_features
from orbitrisk.timeseries.alert_models import MONTHS
from orbitrisk.timeseries.phenology_models import METHODS, WEIGHT, YEARS, C
from orbitrisk.timeseries.reliability_models import REGION_NAMES

Data = dict[str, Any]


def prioritize(rows: list[Data], percent: int = 10) -> int:
    """Rank raw probabilities. A missing model must never shrink its denominator."""
    if type(percent) is not int or not 1 <= percent <= 100:
        raise ValueError("Part de surveillance invalide.")
    if len({r["department"] for r in rows}) != len(rows):
        raise ValueError("Département dupliqué.")
    for row in rows:
        scores = row["predictions"]
        if scores.keys() != set(METHODS) or any(not 0 <= p <= 1 for p in scores.values()):
            raise ValueError("Probabilités incomplètes ou invalides.")
        row["selected"] = {}
    budget = (len(rows) * percent + 99) // 100
    for method in METHODS:
        ordered = sorted(rows, key=lambda r: (-r["predictions"][method], r["department"]))
        for index, row in enumerate(ordered):
            row["selected"][method] = index < budget
    return budget


def random_range(groups: list[tuple[int, int, int]]) -> tuple[int, int]:
    """Quantiles of independent uniform draws without replacement within crop-years."""
    counts = [1]
    for n, positives, selected in groups:
        if not (0 <= positives <= n and 0 <= selected <= n):
            raise ValueError("Effectifs de surveillance impossibles.")
        # Number of subsets with j hits. Exact integer convolution, no simulation.
        ways = [
            comb(positives, j) * comb(n - positives, selected - j)
            for j in range(min(selected, positives) + 1)
        ]
        updated = [0] * (len(counts) + len(ways) - 1)
        for i, count in enumerate(counts):
            for j, number in enumerate(ways):
                updated[i + j] += count * number
        counts = updated
    total = sum(counts)

    def quantile(numerator: int) -> int:
        cumulative = 0
        for i, count in enumerate(counts):
            cumulative += count
            if 40 * cumulative >= numerator * total:
                return i
        raise AssertionError("Distribution aléatoire incomplète.")

    return quantile(1), quantile(39)


def scores(rows: list[Data]) -> Data:
    n = len(rows)
    positives = sum(r["actual"] for r in rows)
    per_year: dict[int, list[Data]] = defaultdict(list)
    for r in rows:
        per_year[r["year"]].append(r)
    metrics = {}
    for method in METHODS:
        chosen = [r for r in rows if r["selected"][method]]
        tp = sum(r["actual"] for r in chosen)
        # Within a region, condition the reference draw on the actual local count.
        expected = fsum(
            sum(r["actual"] for r in group) * sum(r["selected"][method] for r in group) / len(group)
            for group in per_year.values()
        )
        metrics[method] = dict(
            brier=fsum((r["predictions"][method] - r["actual"]) ** 2 for r in rows) / n
            if n
            else None,
            tp=tp,
            fp=len(chosen) - tp,
            fn=positives - tp,
            precision=tp / len(chosen) if chosen else None,
            recall=tp / positives if positives else None,
            selected=len(chosen),
            expected=expected,
        )
    return dict(
        n=n,
        positives=positives,
        methods=metrics,
        frequency_brier=(
            fsum((r["frequency"] - r["actual"]) ** 2 for r in rows) / n if n else None
        ),
    )


def _period(batch: Data, year: int) -> Data:
    month = batch["month"]
    end = (date(year, month - 1, 1) - timedelta(days=1)).isoformat()
    rows = sorted((r for r in batch["rows"] if r["year"] == year), key=lambda r: r["department"])
    folds = {f["region"]: f for f in batch["folds"] if f["year"] == year}
    for region, fold in folds.items():
        local = [r["department"] for r in rows if r["region"] == region]
        if (
            fold["month"] != month
            or sorted(fold["test_departments"]) != local
            or not set(local) <= set(backtest.REGIONS[region])
            or set(fold["train_departments"]).intersection(backtest.REGIONS[region])
            or any(t > year - 2 for t in fold["train_years"])
        ):
            raise ValueError("Séparation historique ou régionale invalide.")
    for r in rows:
        fold = folds[r["region"]]
        if (
            r["month"] != month
            or r["as_of"] != date(year, month, 1).isoformat()
            or r["observed_through"] != end
            or r["last_year"] > year - 2
            or r["train_n"] != fold["train_n"]
            or r["last_year"] != fold["last_year"]
            or r["frequency"] != fold["train_positives"] / fold["train_n"]
            or [s["month"] for s in r["series"]] != list(range(1, month - 1))
        ):
            raise ValueError("Prévision incohérente avec l’entraînement ou la fenêtre.")
    budget = prioritize(rows)
    if any(r["actual"] not in (0, 1) for r in rows):
        raise ValueError("Observation de test invalide.")
    return dict(year=year, month=month, observed_through=end, rows=rows, budget=budget)


def _summary(periods: list[Data], month: int) -> Data:
    dates = [p for p in periods if p["month"] == month]
    rows = [r for p in dates for r in p["rows"]]
    return dict(
        month=month,
        scores=scores(rows),
        annual={str(p["year"]): scores(p["rows"]) for p in dates},
        recent=scores([r for r in rows if r["year"] >= 2022]),
        regional={c: scores([r for r in rows if r["region"] == c]) for c in REGION_NAMES},
    )


def with_budget(data: Data, percent: int) -> Data:
    """Re-rank existing predictions while preserving the original report unchanged."""
    periods = []
    for p in data["periods"]:
        rows = [r.copy() for r in p["rows"]]
        periods.append(dict(p, rows=rows, budget=prioritize(rows, percent)))
    return dict(crop=data["crop"], periods=periods, summary=[_summary(periods, m) for m in MONTHS])


def evaluate(batches: list[Data]) -> Data:
    if tuple(sorted(b["month"] for b in batches)) != MONTHS:
        raise ValueError("Dates absentes ou dupliquées.")
    crop = batches[0]["crop"]
    periods: list[Data] = []
    expected = {(y, c) for y in YEARS for c in REGION_NAMES}
    for b in sorted(batches, key=lambda d: d["month"]):
        if any(b[k] != batches[0][k] for k in ("crop", "sources", "sklearn_version")):
            raise ValueError("Éditions ou cultures incompatibles.")
        if (
            len(b["folds"]) != len(expected)
            or {(f["year"], f["region"]) for f in b["folds"]} != expected
            or any(r["year"] not in YEARS or r["region"] not in REGION_NAMES for r in b["rows"])
        ):
            raise ValueError("Années ou régions manquantes, dupliquées ou inattendues.")
        periods.extend(_period(b, year) for year in YEARS)
    return dict(
        schema=1,
        crop=crop,
        years=list(YEARS),
        months=list(MONTHS),
        regions=REGION_NAMES,
        calendar=phenology_features.CALENDARS[crop],
        periods=periods,
        summary=[_summary(periods, m) for m in MONTHS],
        sklearn_version=batches[0]["sklearn_version"],
        fields={str(m): phenology_features.fields(crop, m) for m in MONTHS},
        policy=dict(
            target="drop_10",
            lag=2,
            normal_from=2009,
            min_vegetation_years=3,
            min_climate_years=5,
            logistic_c=C,
            blend_trajectory_weight=WEIGHT,
            inspection_share=0.1,
            tie_breaker="department",
            verified_historical_availability=False,
        ),
    )
