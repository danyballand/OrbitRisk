"""Matched July yield forecasts, with separate temporal and regional holdouts."""

from statistics import fmean
from typing import Any

from orbitrisk.timeseries import backtest, crop_models, dated, fields

Data = dict[str, Any]
YEARS = tuple(range(2019, 2026))
METHODS = ("frequency", "weather", *crop_models.METHODS[1:])
NO_TRAIN = "Historique insuffisant hors région, avant la campagne précédente."
NO_AREA = "Aucune surface cultivée positive documentée deux ans auparavant."


def fit(
    region: str,
    year: int,
    train: list[Data],
    test: list[Data],
    weather: tuple[str, ...],
    features: tuple[str, ...],
) -> tuple[dict[str, Data], Data]:
    """Accept an unlabelled test set only. Both feature sets share every row."""
    seen = set()
    for part, rows in (("train", train), ("test", test)):
        for row in rows:
            key = row["department"], row["year"]
            training = part == "train"
            if (
                key in seen
                or key[0] not in fields.REGIONS
                or (fields.REGIONS[key[0]] == region) == training
                or (training and (key[1] > year - 2 or row["y"] not in (0, 1)))
                or (not training and (key[1] != year or "y" in row or "actual" in row))
            ):
                raise ValueError("Campagne, région ou cible incompatible avec le test.")
            seen.add(key)
    labels = [r["y"] for r in train]
    years = [r["year"] for r in train]
    audit = dict(
        region=region,
        year=year,
        as_of=f"{year}-07-01",
        train_n=len(train),
        last_year=max(years, default=None),
        train_positives=sum(labels),
        train=[f"{r['department']}-{r['year']}" for r in train],
        test=[r["department"] for r in test],
    )
    if not test or len(labels) < dated.MIN_TRAIN or len(set(years)) < 2 or set(labels) != {0, 1}:
        return {}, audit | dict(reason=NO_TRAIN if test else "Aucun département admissible.")

    def matrix(rows: list[Data], columns: tuple[str, ...]) -> list[list[float]]:
        return [[r["x"][k] for k in columns] for r in rows]

    values, diagnostic = crop_models.fit_predict(
        matrix(train, features), labels, years, matrix(test, features)
    )
    baseline = crop_models.logistic(matrix(train, weather), labels, matrix(test, weather))
    predictions = {
        row["department"]: p | dict(weather=w)
        for row, p, w in zip(test, values, baseline, strict=True)
    }
    return predictions, audit | dict(reason=None, model=diagnostic)


def issue(audit: Data, probabilities: Data | None, reason: str | None) -> Data:
    diagnostic = audit.get("model", {}) if probabilities else {}
    if bool(probabilities) == bool(reason):
        raise ValueError("Chaque abstention exige un motif.")
    if probabilities and (
        probabilities.keys() != set(METHODS) or not all(0 <= p <= 1 for p in probabilities.values())
    ):
        raise ValueError("Comparaison incomplète ou probabilité invalide.")
    return dict(
        train_n=audit["train_n"],
        last_year=audit["last_year"],
        probabilities=probabilities,
        reason=reason,
        calibrated=diagnostic.get("calibrated", False),
        calibration_n=diagnostic.get("calibration_n", 0),
        calibration_weight=diagnostic.get("weight"),
        calibration_reason=diagnostic.get("calibration_reason"),
    )


def replay(
    records: list[Data],
    weather: tuple[str, ...],
    features: tuple[str, ...],
) -> tuple[list[Data], list[Data]]:
    """One crop at a time. Never use final acreage or yield to decide who gets a forecast."""
    by_key = {(r["department"], r["year"]): r for r in records}
    if (
        len(by_key) != len(records)
        or len({r["crop"] for r in records}) != 1
        or any(fields.REGIONS.get(r["department"]) != r["region"] for r in records)
    ):
        raise ValueError("Observations dupliquées, cultures ou régions incompatibles.")
    audits = []
    pending = {}
    for year in YEARS:
        for region, codes in backtest.REGIONS.items():
            train = [
                dict(department=r["department"], year=r["year"], x=r["features"], y=r["actual"])
                for r in records
                if r["year"] <= year - 2
                and r["region"] != region
                and not r["reason"]
                and r["actual"] is not None
            ]
            reasons = {}
            test = []
            for code in codes:
                current = by_key[code, year]
                reason = current["reason"]
                if not current["reference_ha"] or current["reference_ha"] <= 0:
                    reason = NO_AREA
                reasons[code] = reason
                if not reason:
                    test.append(dict(department=code, year=year, x=current["features"]))
            probabilities, audit = fit(region, year, train, test, weather, features)
            audits.append(audit)
            for code in codes:
                pending[code, year] = issue(
                    audit, probabilities.get(code), reasons[code] or audit["reason"]
                )
    # Join the present year's production and acreage after all predictions are frozen.
    sites = []
    for code in sorted(fields.REGIONS):
        seasons = []
        for year in YEARS:
            r = by_key[code, year]
            seasons.append(
                {
                    k: r[k]
                    for k in ("year", "actual", "change_pct", "features", "area_ha", "reference_ha")
                }
                | pending[code, year]
            )
        sites.append(dict(code=code, name=r["name"], region=r["region"], seasons=seasons))
    return sites, audits


def rows(sites: list[Data]) -> list[Data]:
    return [
        dict(department=s["code"], region=s["region"], name=s["name"], **season)
        for s in sites
        for season in s["seasons"]
    ]


def score(roster: list[Data]) -> Data:
    issued = [r for r in roster if r["probabilities"] is not None]
    checked = [r for r in issued if r["actual"] is not None]
    brier, mean = {}, {}
    for method in METHODS:
        brier[method] = (
            fmean((r["probabilities"][method] - r["actual"]) ** 2 for r in checked)
            if checked
            else None
        )
        mean[method] = fmean(r["probabilities"][method] for r in checked) if checked else None
    return dict(
        n=len(checked),
        issued=len(issued),
        positives=sum(r["actual"] for r in checked),
        calibrated_n=sum(r["calibrated"] for r in checked),
        signal_n=sum((r["calibration_weight"] or 0) > 0 for r in checked),
        departments=len({r["department"] for r in checked}),
        brier=brier,
        mean=mean,
    )


def evaluate(roster: list[Data]) -> Data:
    """Compare on all paired rows and separately where calibration really ran."""
    years = sorted({r["year"] for r in roster})
    checked = [r for r in roster if r["probabilities"] and r["actual"] is not None]
    bins = []
    for method in METHODS:
        for i in range(5):
            group = [r for r in checked if min(int(r["probabilities"][method] * 5), 4) == i]
            if group:
                bins.append(
                    dict(
                        model=method,
                        lower=i / 5,
                        upper=(i + 1) / 5,
                        n=len(group),
                        expected=fmean(r["probabilities"][method] for r in group),
                        observed=fmean(r["actual"] for r in group),
                    )
                )
    return dict(
        summary=score(roster),
        annual={str(y): score([r for r in roster if r["year"] == y]) for y in years},
        without_year={str(y): score([r for r in roster if r["year"] != y]) for y in years},
        adjusted=score([r for r in roster if r["calibrated"]]),
        reliability=bins,
    )
