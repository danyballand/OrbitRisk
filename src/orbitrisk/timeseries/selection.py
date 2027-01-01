"""Issue or withhold phase-30 forecasts according to earlier evidence only."""

from collections import Counter
from math import fsum
from typing import Any

from orbitrisk.timeseries import backtest
from orbitrisk.timeseries import selection_rules as rules
from orbitrisk.timeseries.alert_models import MONTHS
from orbitrisk.timeseries.signal_models import YEARS

Data = dict[str, Any]


def _predict(row: Data, decision: Data, reference: str) -> Data:
    if (
        row["department"] not in backtest.REGIONS[decision["region"]]
        or row["last_year"] > row["year"] - rules.LAG
    ):
        raise ValueError("Échantillon de test incompatible.")
    raw = None
    if decision["candidate"]:
        algo, method = decision["candidate"].split(".")
        raw = row["predictions"][algo][method]
    probability = raw if decision["status"] == "issued" else None
    if decision["status"] == "issued" and probability is None:
        raise ValueError("Modèle retenu sans prévision.")
    forecast = dict(
        probability=probability,
        alert=None if probability is None else probability >= 0.5,
        base=row["predictions"]["forest"][reference],
        unfiltered=raw,
    )
    # Only now attach outcomes for evaluation. Frequency is an audit comparator.
    return dict(
        **forecast,
        **{
            k: row[k]
            for k in (
                "id",
                "department",
                "region",
                "year",
                "month",
                "as_of",
                "observed_through",
                "train_n",
                "last_year",
                "frequency",
                "site",
                "actual",
                "change_pct",
            )
        },
    )


def _brier(rows: list[Data], field: str) -> float | None:
    if not rows:
        return None
    errors = []
    for row in rows:
        p = row[field] if row[field] is not None else row["frequency"]
        if not 0 <= p <= 1 or row["actual"] not in (0, 1):
            raise ValueError("Prévision ou observation invalide.")
        errors.append((row["actual"] - p) ** 2)
    return fsum(errors) / len(rows)


def scores(rows: list[Data]) -> Data:
    emitted = [r for r in rows if r["probability"] is not None]
    tp = sum(r["actual"] for r in emitted if r["alert"])
    fp = sum(not r["actual"] for r in emitted if r["alert"])
    positives = sum(r["actual"] for r in rows)
    return dict(
        n=len(rows),
        positives=positives,
        issued=len(emitted),
        coverage=len(emitted) / len(rows) if rows else None,
        abstentions=len(rows) - len(emitted),
        missed_abstaining=positives - sum(r["actual"] for r in emitted),
        tp=tp,
        fp=fp,
        fn=positives - tp,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / positives if positives else None,
        brier=_brier(emitted, "probability"),
        frequency_brier=_brier(emitted, "frequency"),
        combined_brier=_brier(rows, "probability"),
        overall_frequency=_brier(rows, "frequency"),
        base_brier=_brier(rows, "base"),
        unfiltered_brier=_brier(rows, "unfiltered"),
    )


def _summary(periods: list[Data], month: int) -> Data:
    at_date = [p for p in periods if p["month"] == month]
    cases = [r for p in at_date for r in p["rows"]]
    codes = sorted({r["region"] for r in cases})
    return dict(
        month=month,
        scores=scores(cases),
        annual={str(p["year"]): scores(p["rows"]) for p in at_date},
        without_year={str(y): scores([r for r in cases if r["year"] != y]) for y in YEARS},
        regional={code: scores([r for r in cases if r["region"] == code]) for code in codes},
        reasons=dict(
            Counter(p["decisions"][r["region"]]["status"] for p in at_date for r in p["rows"])
        ),
    )


def _panel(panel: Data, history: dict[tuple[str, int, str], list[Data]]) -> Data:
    periods = []
    key = panel["key"]
    seen = set()
    for period in panel["periods"]:
        year, month = period["year"], period["month"]
        regions = sorted({r["region"] for r in period["rows"]})
        decisions = {
            region: rules.decide(history[key, month, region], key, region, year, month)
            for region in regions
        }
        records = []
        for r in period["rows"]:
            identity = (year, month, r["department"])
            if identity in seen or r["year"] != year or r["month"] != month:
                raise ValueError("Prévision de test dupliquée ou décalée.")
            seen.add(identity)
            records.append(_predict(r, decisions[r["region"]], panel["methods"][0]))
        periods.append(
            dict(
                year=year,
                month=month,
                observed_through=period["observed_through"],
                decisions=decisions,
                rows=records,
            )
        )
    return dict(
        key=key,
        periods=periods,
        summary=[_summary(periods, m) for m in MONTHS],
        candidates=rules.candidates(key),
        reference="forest." + panel["methods"][0],
    )


def evaluate(batches: list[Data], outer: Data) -> Data:
    if tuple(sorted(b["month"] for b in batches)) != MONTHS:
        raise ValueError("Échéances manquantes ou dupliquées.")
    history: dict[tuple[str, int, str], list[Data]] = {}
    for b in batches:
        if b["version"] != outer["version"] or b["crop"] != outer["crop"]:
            raise ValueError("Édition de Signaux incompatible.")
        for f in b["history"]:
            if f["month"] != b["month"]:
                raise ValueError("Échéance de validation incohérente.")
            history.setdefault((f["panel"], f["month"], f["region"]), []).append(f)
    return dict(
        schema=1,
        crop=outer["crop"],
        signals_version=outer["version"],
        years=list(YEARS),
        months=list(MONTHS),
        regions=outer["regions"],
        panels=[_panel(p, history) for p in outer["panels"]],
        policy=dict(
            eligibility="Chaque validation et chaque apprentissage écartent la région testée.",
            min_rank_years=rules.MIN_YEARS,
            min_rank_n=rules.MIN_CASES,
            min_per_class=rules.MIN_CLASS,
            min_check_n=rules.MIN_CHECK,
            lag=rules.LAG,
            target="drop_10",
            threshold=0.5,
            metric="Brier",
            ranking="Brier pondéré par les effectifs. À égalité, moins de variables puis logit.",
            confirmation="Dernière campagne admissible réservée au seul candidat classé premier.",
            abstention="Aucun signal émis. Fréquence utilisée uniquement pour les bilans.",
            verified_historical_availability=False,
        ),
    )
