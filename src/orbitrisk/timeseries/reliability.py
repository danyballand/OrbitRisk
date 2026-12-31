"""Issue regional alerts before matching them to the national evaluation panel."""

from typing import Any

from orbitrisk.timeseries import alert_calibration as calibration
from orbitrisk.timeseries import backtest
from orbitrisk.timeseries.alert_models import MONTHS, PARAMS, WEIGHTS
from orbitrisk.timeseries.alerts import TEST_YEARS
from orbitrisk.timeseries.reliability_models import REGION_NAMES

Data = dict[str, Any]
BUDGETS = {"alert": 20, "strict": 10}


def _decision(p: float | None, threshold: float | None) -> bool | None:
    if p is None or threshold is None:
        return None
    return p >= threshold


def issue(region_run: Data) -> tuple[list[Data], list[Data]]:
    """Only non-local scores made before the issue date may enter either fit."""
    region = region_run["region"]
    held = set(backtest.REGIONS[region])
    month = region_run["month"]
    for row in region_run["history"]:
        if row["held_out"] != region or row["department"] in held or row["month"] != month:
            raise ValueError("Échantillon de calibrage contaminé.")
    for fold in region_run["folds"]:
        if (
            held.intersection(fold["train_departments"])
            or fold["region"] != region
            or fold["month"] != month
            or (fold["last_year"] is not None and fold["last_year"] > fold["year"] - 2)
        ):
            raise ValueError("Exclusion géographique ou temporelle incorrecte.")

    rows = []
    audit = []
    for year in TEST_YEARS:
        past = [r for r in region_run["history"] if r["year"] < year]
        fits = {
            k: calibration.calibrate(past, year, month, max_fpr_pct=cap)
            for k, cap in BUDGETS.items()
        }
        audit.append(dict(region=region, month=month, year=year, **fits))
        standard, strict = fits["alert"], fits["strict"]
        for r in region_run["rows"]:
            if r["year"] != year:
                continue
            if (
                r["department"] not in held
                or r["region"] != region
                or r["month"] != month
                or r["as_of"] != standard["cutoff"]
                or r["last_year"] > year - 2
            ):
                raise ValueError("Prévision hors périmètre.")
            risk = None
            if standard["status"] != "insufficient":
                risk = calibration.apply(standard, r["balanced"])
            # Both rules share the same fitted sigmoid. Decisions use unrounded risk.
            rows.append(
                dict(
                    **r,
                    calibrated=risk,
                    threshold=standard["threshold"],
                    strict_threshold=strict["threshold"],
                    alert=_decision(risk, standard["threshold"]),
                    strict=_decision(risk, strict["threshold"]),
                    reason=standard["reason"],
                    strict_reason=strict["reason"],
                    calibration_n=standard["n"],
                    calibration_undated=standard["undated"],
                )
            )
    return rows, audit


def _scores(rows: list[Data]) -> Data:
    scores = {}
    for method in ("national", *BUDGETS):
        flags = [dict(actual=r["actual"], issued=int(bool(r[method]))) for r in rows]
        metrics = calibration.stats(flags, "issued", 0.5)
        metrics.pop("brier")
        abstained = [r for r in rows if r[method] is None]
        metrics.update(
            abstentions=len(abstained),
            missed_while_abstaining=sum(r["actual"] for r in abstained),
        )
        scores[method] = metrics
    return scores


def _summary(month: int, rows: list[Data]) -> Data:
    paired = [r for r in rows if r["paired"]]
    years = sorted({r["year"] for r in paired})
    regions = sorted({r["region"] for r in paired})
    return dict(
        month=month,
        scores=_scores(paired),
        annual={str(y): _scores([r for r in paired if r["year"] == y]) for y in years},
        without_year={str(y): _scores([r for r in paired if r["year"] != y]) for y in years},
        regional={code: _scores([r for r in paired if r["region"] == code]) for code in regions},
    )


def _match(rows: list[Data], reference: Data) -> list[Data]:
    """Fail closed on any selection change instead of quietly intersecting cohorts."""
    by_id = {r["id"]: r for r in rows}
    keys = {r["id"] for r in reference["rows"]}
    if len(by_id) != len(rows) or len(keys) != len(reference["rows"]) or by_id.keys() != keys:
        raise ValueError("Campagnes différentes du bilan national ou doublon.")
    matched = []
    for ref in reference["rows"]:
        row = by_id[ref["id"]]
        if any(
            row[k] != ref[k]
            for k in (
                "year",
                "department",
                "month",
                "as_of",
                "observed_through",
                "actual",
                "change_pct",
            )
        ):
            raise ValueError("Observations nationales et régionales incompatibles.")
        matched.append(dict(**row, national=ref["alert"], paired=ref["paired"]))
    return matched


def evaluate(inputs: list[Data], national: Data) -> tuple[Data, list[Data]]:
    months = {m["month"]: m for m in inputs}
    if set(months) != set(MONTHS) or len(inputs) != len(MONTHS):
        raise ValueError("Échéances manquantes ou dupliquées.")
    periods, summary, audit = [], [], []
    for month in MONTHS:
        run = months[month]
        for k in ("crop", "features", "harvest_sha256", "environment_sha256", "sklearn_version"):
            if run[k] != national[k]:
                raise ValueError(f"Versions de comparaison incompatibles pour {k}.")
        regions = [r["region"] for r in run["regions"]]
        if set(regions) != set(REGION_NAMES) or len(regions) != len(REGION_NAMES):
            raise ValueError("Couverture régionale incomplète.")
        predictions = []
        for region_run in run["regions"]:
            issued, fitted = issue(region_run)
            predictions.extend(issued)
            audit.extend(fitted)
        month_rows = []
        for reference in national["periods"]:
            if reference["month"] != month:
                continue
            year = reference["year"]
            rows = _match([r for r in predictions if r["year"] == year], reference)
            month_rows.extend(rows)
            periods.append(
                dict(
                    year=year,
                    month=month,
                    observed_through=reference["observed_through"],
                    rows=rows,
                )
            )
        summary.append(_summary(month, month_rows))

    data = dict(
        schema=1,
        crop=national["crop"],
        national_version=national["version"],
        years=list(TEST_YEARS),
        months=list(MONTHS),
        regions=REGION_NAMES,
        departments=backtest.REGIONS,
        periods=sorted(periods, key=lambda p: (p["year"], p["month"])),
        summary=summary,
        policy=dict(
            target="drop_10",
            gap_months=1,
            lag=2,
            verified_historical_availability=False,
            regional_exclusion="Apprentissage, scores historiques et calibrage.",
            max_historical_fpr_pct=BUDGETS,
            criterion="F2",
            contribution="Score brut de classe 1, écarts parent-enfant moyens par variable.",
            comparison="Cas communs aux quatre mois. Une abstention ne produit aucun signal.",
            params=PARAMS,
            class_weight=WEIGHTS["balanced"],
        ),
        **{
            k: national[k]
            for k in ("sklearn_version", "features", "harvest_sha256", "environment_sha256")
        },
    )
    return data, audit
