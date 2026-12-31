"""Chronological decision replay, with calendar matching only after the alerts are issued."""

from datetime import date, timedelta
from typing import Any

from orbitrisk.timeseries import alert_calibration as calibration
from orbitrisk.timeseries.alert_models import MONTHS

Data = dict[str, Any]
Case = tuple[int, str]
TEST_YEARS = tuple(range(2021, 2026))


def _case(row: Data) -> Case:
    return row["year"], row["department"]


def _scores(rows: list[Data], *, include_abstentions: bool = False) -> Data:
    calibrated = [r for r in rows if r["calibrated"] is not None]
    decisions = [r for r in calibrated if r["alert"] is not None]
    adjusted = calibration.stats(calibrated, "calibrated", 0.5)
    if include_abstentions:
        # Measure the end-to-end warning system. An abstention sends no warning.
        # Keep the Brier score of the probability, not that of the binary decision.
        flags = [dict(actual=r["actual"], issued=float(bool(r["alert"]))) for r in calibrated]
        alerts = calibration.stats(flags, "issued", 0.5)
        alerts["brier"] = adjusted["brier"]
    else:
        alerts = calibration.stats(decisions, "calibrated", "threshold")
    return dict(
        raw=calibration.stats(rows, "raw", 0.5),
        balanced=calibration.stats(rows, "balanced", 0.5),
        calibrated=adjusted,
        alert=alerts,
    )


def _period(records: list[Data], fold: Data) -> Data:
    year, month = fold["year"], fold["month"]
    # Later campaigns are never handed to the calibrator. It also checks the
    # actual publication date of the six harvests required for each outcome.
    history = [r for r in records if r["month"] == month and r["year"] < year]
    fit = calibration.calibrate(history, year, month)
    threshold = fit["threshold"]
    end = (date(year, month - 1, 1) - timedelta(days=1)).isoformat()
    rows = []
    for r in records:
        if (r["year"], r["month"]) != (year, month):
            continue
        if r["observed_through"] != end or r["as_of"] != fit["cutoff"]:
            raise ValueError("Fenêtre de prévision incohérente.")
        p = None if fit["status"] == "insufficient" else calibration.apply(fit, r["balanced"])
        issued = None if p is None or threshold is None else p >= threshold
        rows.append(dict(**r, calibrated=p, threshold=threshold, alert=issued, paired=False))
    if len(rows) != fold["test_n"] and not fold["error"]:
        raise ValueError("Prédictions manquantes pour cette échéance.")
    return dict(
        year=year,
        month=month,
        observed_through=end,
        train_n=fold["train_n"],
        train_positives=fold["train_positives"],
        error=fold["error"],
        calibration=fit,
        scores=_scores(rows),
        rows=rows,
    )


def _match(periods: list[Data]) -> dict[int, dict[Case, Data]]:
    """Match held-out cases without conditioning on a successful threshold search."""
    tables: dict[int, dict[Case, Data]] = {m: {} for m in MONTHS}
    outcomes: dict[Case, int] = {}
    for period in periods:
        table = tables[period["month"]]
        for row in period["rows"]:
            key = _case(row)
            if key in table or outcomes.setdefault(key, row["actual"]) != row["actual"]:
                raise ValueError("Cas dupliqué ou cible différente entre les échéances.")
            table[key] = row
    shared = set.intersection(
        *({k for k, r in table.items() if r["calibrated"] is not None} for table in tables.values())
    )
    for table in tables.values():
        for key, row in table.items():
            row["paired"] = key in shared
    return tables


def _summary(tables: dict[int, dict[Case, Data]]) -> tuple[list[Data], list[Data]]:
    cases = sorted(k for k, r in tables[MONTHS[0]].items() if r["paired"])
    first = {k: next((m for m in MONTHS if tables[m][k]["alert"]), None) for k in cases}
    calendar = [
        dict(
            year=y,
            department=c,
            actual=tables[MONTHS[0]][y, c]["actual"],
            first_alert=first[y, c],
            decisions=sum(tables[m][y, c]["alert"] is not None for m in MONTHS),
        )
        for y, c in cases
    ]
    summary = []
    for m in MONTHS:
        rows = [tables[m][k] for k in cases]
        signals = [
            dict(actual=tables[m][k]["actual"], issued=int(when is not None and when <= m))
            for k, when in first.items()
        ]
        early = calibration.stats(signals, "issued", 0.5)
        early.pop("brier")
        early["no_decisions"] = sum(
            all(tables[t][key]["alert"] is None for t in MONTHS if t <= m) for key in cases
        )
        early["first_tp"] = sum(tables[m][k]["actual"] for k in cases if first[k] == m)
        early["first_fp"] = sum(first[k] == m for k in cases) - early["first_tp"]
        years = sorted({r["year"] for r in rows})
        annual = {
            str(y): _scores([r for r in rows if r["year"] == y], include_abstentions=True)
            for y in years
        }
        summary.append(
            dict(
                month=m,
                years=years,
                abstentions=sum(r["alert"] is None for r in rows),
                scores=_scores(rows, include_abstentions=True),
                early=early,
                annual=annual,
                without_year={
                    str(y): _scores([r for r in rows if r["year"] != y], include_abstentions=True)
                    for y in years
                    if len(years) > 1
                },
                decided=_scores([r for r in rows if r["alert"] is not None]),
            )
        )
    return summary, calendar


def _pilot(tables: dict[int, dict[Case, Data]], pilot: Data) -> Data:
    """Compare with the frozen Sentinel-2 replay only on the exact same labels and dates."""
    prior = pilot["backtest"]
    result = []
    for horizon in prior["horizons"]:
        m = horizon["month"]
        rows = []
        for old in horizon["rows"]:
            current = tables[m].get(_case(old))
            if current is None or not current["paired"]:
                continue
            if (
                old["actual"] != current["actual"]
                or old["observed_through"] != current["observed_through"]
            ):
                raise ValueError("Comparaison impossible entre les deux éditions agricoles.")
            rows.append(dict(**current, sentinel=old["trajectory"]))
        scores = _scores(rows, include_abstentions=True)
        scores["sentinel"] = calibration.stats(rows, "sentinel", 0.5)
        result.append(
            dict(
                month=m, rows=rows, scores=scores, abstentions=sum(r["alert"] is None for r in rows)
            )
        )
    return dict(version=pilot["version"], horizons=result)


def evaluate(inputs: Data, pilot: Data | None = None) -> Data:
    """From independent raw hindcasts to a reproducible offline decision record."""
    crop = inputs["crop"]
    if pilot and (
        pilot["crop"] != crop
        or any(
            inputs[key] != pilot["backtest"][key]
            for key in ("harvest_sha256", "environment_sha256")
        )
    ):
        raise ValueError("Éditions de récolte ou de météo incompatibles.")
    folds = {(f["year"], f["month"]): f for f in inputs["folds"]}
    if len(folds) != len(inputs["folds"]):
        raise ValueError("Période d’apprentissage dupliquée.")
    periods = [_period(inputs["rows"], folds[y, m]) for y in TEST_YEARS for m in MONTHS]
    tables = _match(periods)
    summary, calendar = _summary(tables)
    return dict(
        schema=1,
        crop=crop,
        years=list(TEST_YEARS),
        months=list(MONTHS),
        pilot_codes=[s["code"] for s in pilot["sites"]] if pilot else [],
        periods=periods,
        summary=summary,
        first_alerts=calendar,
        pilot=_pilot(tables, pilot) if pilot else None,
        policy=dict(
            **inputs["policy"],
            calibration_years_min=3,
            events_min=10,
            negatives_min=10,
            criterion="F2",
            max_historical_fpr=0.20,
            paired="Quatre échéances documentées, historique suffisant, abstentions incluses.",
            threshold="De 1 à 99 % par point, puis moins de fausses alertes et seuil le plus haut.",
            comparison="Une abstention ne produit aucun signal. Les baisses restent manquées.",
        ),
        **{
            k: inputs[k]
            for k in ("sklearn_version", "features", "harvest_sha256", "environment_sha256")
        },
    )
