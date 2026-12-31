"""Chronological, paired departmental loss forecasts using monthly parcel indices.

Each July and August model shares the June training cohort and notice cutoff.
Test rows are paired only after forecasting. Missing indicators and training
medians preserve partial trajectories without consulting subsequent months.
"""

import hashlib
import math
from datetime import date, timedelta
from statistics import median
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import backtest, forecast, training
from orbitrisk.timeseries.forecast_metrics import score

Data = dict[str, Any]
Key = tuple[str, int]
HORIZONS = (6, 7, 8)
INDICES = ("ndvi", "ndmi")
YEARS = range(2018, 2026)
TEST = range(2021, 2026)
MIN_TRAIN = 10
METHODS = ("baseline", "weather", "last", "growth", "trajectory", "availability")


def _signals(sites: list[Data]) -> dict[Key, Data]:
    signals: dict[Key, Data] = {}
    seen = set()
    for site in sites:
        code = site["code"]
        if code not in harvest.DEPARTMENTS or code in seen:
            raise ValueError("Département invalide ou répété.")
        seen.add(code)
        for season in site["seasons"]:
            year = season["year"]
            if type(year) is not int or year not in YEARS or (code, year) in signals:
                raise ValueError("Campagne invalide ou dupliquée.")
            values: Data = {}
            for entry in season["months"]:
                m = entry["month"]
                if type(m) is not int or not 3 <= m <= 8 or f"ndvi_{m}" in values:
                    raise ValueError("Mois de campagne invalide ou dupliqué.")
                for index in INDICES:
                    value = entry[index]
                    if value is not None and (
                        type(value) not in (int, float) or not -1 <= value <= 1
                    ):
                        raise ValueError("Indice satellitaire invalide.")
                    values[f"{index}_{m}"] = value
            signals[code, year] = values
    return signals


def _scores(rows: list[Data]) -> Data:
    actual = [r["actual"] for r in rows]
    return {k: score("drop_10", actual, [r[k] for r in rows]) for k in METHODS}


def _comparison(annual: dict[str, Data], reference: str) -> Data:
    """Omit one test year at a time without refitting. Each remaining case has equal weight."""
    gains = {
        year: scores[reference]["brier"] - scores["trajectory"]["brier"]
        for year, scores in annual.items()
    }
    counts = {year: scores[reference]["n"] for year, scores in annual.items()}
    total = sum(counts.values())
    without_year = [
        math.fsum(gain * counts[y] for y, gain in gains.items() if y != omitted)
        / (total - counts[omitted])
        for omitted in gains
        if total > counts[omitted]
    ]
    return dict(
        annual=gains,
        years_better=sum(gain > 0 for gain in gains.values()),
        min_without_year=min(without_year, default=None),
        max_without_year=max(without_year, default=None),
    )


def _fit_fold(
    options: backtest.Options,
    weather: list[str],
    signals: dict[Key, Data],
    train: list[Data],
    test: list[Data],
    audit: Data,
    month: int,
) -> list[Data]:
    """Fit once per variant. No threshold selection or filling from held-out data."""
    months = range(3, month - 1)
    columns = [f"{k}_{m}" for m in months for k in INDICES]

    def values(row: Data) -> Data:
        return signals[row["department"], row["year"]]

    # A variable absent from all training rows cannot inform this forecast.
    medians = {}
    for key in columns:
        observed = [v for r in train if (v := values(r).get(key)) is not None]
        if observed:
            medians[key] = median(observed)
    audit.update(medians=medians, models={})
    batch = []
    for r in test:
        missing = [key for key in columns if values(r).get(key) is None]
        gaps = [m for m in months if any(f"{k}_{m}" in missing for k in INDICES)]
        batch.append(
            dict(
                year=r["year"],
                department=r["department"],
                actual=r["y"],
                as_of=r["as_of"],
                observed_through=r["observed_through"],
                observed_months=[m for m in months if m not in gaps],
                missing_months=gaps,
                missing_features=missing,
            )
        )

    # Monthly composites use the same pixels for both indices. Repeating the
    # same missingness feature would alter its effective L2 penalty.
    shared_gaps = {
        f"ndmi_{m}"
        for m in months
        if f"ndvi_{m}" in medians
        and all(
            (values(r).get(f"ndvi_{m}") is None) == (values(r).get(f"ndmi_{m}") is None)
            for r in train
        )
    }

    def vector(r: Data, selected: list[str], flags_only: bool) -> Data:
        x = {key: r["x"][key] for key in weather}
        for key in selected:
            value = values(r).get(key)
            if not flags_only:
                x[key] = value if value is not None else medians[key]
            if key not in shared_gaps:
                x[key + "_missing"] = int(value is None)
        return x

    variants = {
        "weather": [],
        "last": [f"ndvi_{month - 2}"],
        "growth": [f"ndvi_{m}" for m in months],
        "trajectory": columns,
        "availability": columns,
    }
    for method, keys in variants.items():
        selected = [key for key in keys if key in medians]
        flags_only = method == "availability"
        sample = [dict(r, x=vector(r, selected, flags_only)) for r in train]
        fields = list(sample[0]["x"])
        model = forecast._fit(options.snapshot(month, audit["year"]), fields, sample)
        points = [vector(row, selected, flags_only) for row in test]
        audit["sklearn_version"] = model["sklearn_version"]
        audit["models"][method] = dict(
            features=fields,
            train_sha256=model["train_sha256"],
            model_sha256=hashlib.sha256(forecast._json(model)).hexdigest(),
            test_x_sha256=hashlib.sha256(forecast._json(points)).hexdigest(),
            outside_n=sum(bool(forecast._outside(model, x)) for x in points),
        )
        for point, result in zip(points, batch, strict=True):
            output = forecast.predict(model, result["department"], point)
            result[method] = output["linear"]
            if method == "weather":
                result["baseline"] = output["baseline"]
    return batch


def evaluate(crop: str, sites: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate the same held-out department-years at all three forecast dates."""
    options = backtest.Options.model_validate(
        dict(crop=crop, target="drop_10", features="weather", test_from=TEST.start, lag=2)
    )
    signals = _signals(sites)
    codes = sorted(s["code"] for s in sites)
    # A single early NDVI is enough. Never select a spring cohort on summer availability.
    visible = {
        key for key, v in signals.items() if any(v.get(f"ndvi_{m}") is not None for m in (3, 4))
    }
    datasets = {m: training.build(options.snapshot(m, TEST.start)) for m in HORIZONS}
    base = datasets[HORIZONS[0]]
    weather = [f["key"] for f in base["features"]]
    tables: dict[int, dict[Key, Data]] = {}
    for month, data in datasets.items():
        if any(data[k] != base[k] for k in ("features", "harvest_sha256", "environment_sha256")):
            raise ValueError("Éditions ou variables météo incompatibles.")
        table: dict[Key, Data] = {}
        for r in data["rows"]:
            if r["department"] not in codes:
                continue
            key = (r["department"], r["year"])
            end = date(r["year"], month - 1, 1) - timedelta(days=1)
            if (
                key in table
                or r["as_of"] != date(r["year"], month, 1).isoformat()
                or r["observed_through"] != end.isoformat()
            ):
                raise ValueError("Campagne dupliquée ou fenêtre météo incompatible.")
            table[key] = r
        tables[month] = table
    first = tables[HORIZONS[0]]
    if len({r["id"] for r in first.values()}) != len(first):
        raise ValueError("Identifiant de récolte dupliqué.")
    for table in tables.values():
        if table.keys() != first.keys() or any(
            row[k] != first[key][k] for key, row in table.items() for k in ("id", "y", "notice")
        ):
            raise ValueError("Les récoltes diffèrent entre dates.")

    # Only historical rows in this intersection are consumed by _fit_rows.
    common = {
        r["id"]
        for key, r in first.items()
        if key in visible and all(table[key]["eligible"] for table in tables.values())
    }
    outputs: dict[int, dict[Key, Data]] = {m: {} for m in HORIZONS}
    folds: dict[int, list[Data]] = {m: [] for m in HORIZONS}
    for month, table in tables.items():
        rows = sorted(table.values(), key=lambda r: (r["year"], r["department"]))
        for year in TEST:
            train, audit = backtest._fit_rows(options, rows, common, set(), year, HORIZONS[0])
            audit["history_only"] = sum(r["year"] < YEARS.start for r in rows)
            audit["unpaired"] -= audit["history_only"]
            test = [
                table[c, year]
                for c in codes
                if (c, year) in visible and (c, year) in table and table[c, year]["eligible"]
            ]
            audit.update(
                month=month,
                as_of=date(year, month, 1).isoformat(),
                train_ids=[r["id"] for r in train],
                train_positives=sum(r["y"] for r in train),
                test_ids=[r["id"] for r in test],
                test_n=len(test),
                error=None,
            )
            folds[month].append(audit)
            if not test:
                audit["error"] = "Aucun cas test."
            elif len(train) < MIN_TRAIN:
                audit["error"] = "Moins de dix observations d’apprentissage."
            else:
                try:
                    batch = _fit_fold(options, weather, signals, train, test, audit, month)
                    outputs[month].update({(r["department"], year): r for r in batch})
                except forecast.InsufficientData as exc:
                    audit["error"] = str(exc)

    paired = set.intersection(*(set(table) for table in outputs.values()))
    order = sorted(paired, key=lambda k: (k[1], k[0]))
    years = sorted({y for _, y in paired})
    positives = sum(first[key]["y"] for key in paired)
    excluded = []
    for y in TEST:
        for code in codes:
            key = (code, y)
            if key not in paired:
                missing = [m for m in HORIZONS if key not in outputs[m]]
                reasons = []
                if key not in visible:
                    reasons.append("early_ndvi")
                if key not in first:
                    reasons.append("harvest")
                else:
                    reasons.extend(k for m in missing for k in tables[m][key]["reasons"])
                excluded.append(
                    dict(
                        year=y,
                        department=code,
                        months=missing,
                        reasons=sorted(set(reasons)) or ["fit"],
                    )
                )
    horizons = []
    for m in HORIZONS if paired else ():
        results = [outputs[m][k] for k in order]
        for fold in folds[m]:
            fold["paired_n"] = sum(y == fold["year"] for _, y in paired)
        scores = _scores(results)
        annual = {str(y): _scores([r for r in results if r["year"] == y]) for y in years}
        horizons.append(
            dict(
                month=m,
                n=len(results),
                positives=positives,
                scores=scores,
                gain={
                    k: scores["weather"]["brier"] - scores[k]["brier"]
                    for k in ("last", "growth", "trajectory")
                },
                comparisons={
                    k: _comparison(annual, k) for k in ("weather", "growth", "availability")
                },
                rows=results,
                annual=annual,
                folds=folds[m],
            )
        )
    return dict(
        years=years,
        n=len(paired),
        positives=positives,
        horizons=horizons,
        excluded=excluded,
        warning=(
            "Petit échantillon de sites pilotes. Les baisses concernent les rendements "
            "départementaux. "
            "Les déclarations de parcelles et les éditions révisées sont rétrospectives."
            if paired
            else "Pas assez de campagnes, de classes ou de sites comparables aux trois dates."
        ),
        policy=dict(
            crop=crop,
            target=options.target,
            lag=options.lag,
            min_train=MIN_TRAIN,
            model="Régression logistique L2 standardisée",
            threshold=0.5,
            reference=forecast.REFERENCES[options.target],
            support="Au moins un NDVI en mars ou avril. Mêmes campagnes aux trois dates.",
            cutoff="Avis connus contrôlés au 1er juin. Observations arrêtées à M−2.",
            gaps="Médiane d’apprentissage par mois et indice avec indicateur de valeur absente. "
            "Colonnes sans observation en apprentissage ignorées.",
            verified_historical_availability=False,
        ),
        harvest_sha256=base["harvest_sha256"],
        environment_sha256=base["environment_sha256"],
    )
