"""Reissue wine risks without using the target region to calibrate its own forecasts.

Historical forecasts for a peer region S must be fitted without both R and S.
Only the target's dated training set can reveal which of those forecasts have
verifiable outcomes by the issue date. The network mean uses all peer forecasts.
"""

from datetime import date
from functools import cache
from math import fsum
from statistics import mean
from typing import Any

from scipy.optimize import brentq

from orbitrisk.timeseries import (
    alert_calibration,
    alert_models,
    dated,
    fields,
    phenology_models,
    spring,
    wine_models,
)

Data = dict[str, Any]
MIN_CASES = 30
MIN_YEARS = 2
PENALTY = 4.0


def _fit(train: list[Data], fold: Data) -> Data:
    """Fit once per dated exclusion and keep the raw predictions for independent replay."""
    years = sorted({r["year"] for r in train})
    classes = {r["y"] for r in train}
    audit = dict(
        region=fold["region"],
        as_of=fold["as_of"],
        train_n=len(train),
        train_years=years,
        train_sha256=alert_models._digest(train),
        train_available=max((r["available"] for r in train), default=None),
        train_positives=sum(r["y"] for r in train),
    )
    if len(train) < dated.MIN_TRAIN or len(years) < 2 or classes != {0, 1}:
        return audit | dict(reason="Historique insuffisant après double exclusion.", raw={})
    values, model = phenology_models._predict(spring.WEATHER, train, fold["test"])
    if any(not 0 <= p <= 1 for p in values):
        raise ValueError("Probabilité de baisse hors limites.")
    return audit | dict(
        reason=None,
        model=model,
        raw={r["department"]: p for r, p in zip(fold["test"], values, strict=True)},
    )


def _peers(batch: dict[str, Data], excluded: str) -> Data:
    fits = []
    raw = {}
    for region, fold in sorted(batch.items()):
        if region == excluded:
            continue
        train = [r for r in fold["train"] if fields.REGIONS[r["department"]] != excluded]
        fit = _fit(train, fold)
        fits.append(fit)
        raw.update(fit["raw"])
    return dict(excluded=excluded, fits=fits, raw=raw)


def _correct(p: float, offset: float) -> float:
    return alert_calibration.apply(
        dict(coefficient=1, intercept=offset, epsilon=alert_calibration.EPSILON), p
    )


def _offset(history: list[Data]) -> float:
    def gradient(b: float) -> float:
        return fsum(_correct(r["raw"], b) - r["actual"] for r in history) + PENALTY * b

    # The unpenalised gradient has magnitude at most n, so this brackets the unique root.
    bound = len(history) / PENALTY
    return float(brentq(gradient, -bound, bound, xtol=1e-14))


def _weight(history: list[Data], means: dict[int, float], offset: float) -> float:
    """Constrained least squares, with a network-only fallback if all contrasts vanish."""
    contrasts = [_correct(r["raw"], offset) - means[r["year"]] for r in history]
    scale = fsum(x * x for x in contrasts)
    if not scale:
        return 0.0
    cross = fsum(
        x * (r["actual"] - means[r["year"]]) for r, x in zip(history, contrasts, strict=True)
    )
    return min(1.0, max(0.0, cross / scale))


def _issue(fold: Data, year: int, networks: dict[int, Data]) -> tuple[list[Data], Data]:
    import sklearn

    own = _fit(fold["train"], fold)
    history = []
    for row in fold["train"]:
        y, code = row["year"], row["department"]
        if y in networks and code in networks[y]["raw"]:
            history.append(
                dict(
                    year=y,
                    department=code,
                    available=row["available"],
                    actual=row["y"],
                    raw=networks[y]["raw"][code],
                )
            )
    years = sorted({r["year"] for r in history})
    current = networks[year]["raw"]
    reason = None
    if (
        len(years) < MIN_YEARS
        or len(history) < MIN_CASES
        or {r["actual"] for r in history} != {0, 1}
    ):
        reason = "Historique insuffisant pour la calibration à cette date."
    elif not current:
        reason = "Aucune prévision disponible hors région."

    offset = weight = None
    means: dict[int, float] = {}
    if reason is None:
        offset = _offset(history)
        means = {
            y: mean(_correct(p, offset) for p in networks[y]["raw"].values())
            for y in [*years, year]
        }
        weight = _weight(history, means, offset)
    network = means.get(year)
    common = dict(
        region=fold["region"],
        as_of=fold["as_of"],
        horizon=fold["horizon"],
        year=year,
        frequency=own["train_positives"] / own["train_n"],
        history_n=len(history),
        history_years=years,
        history_available=max((r["available"] for r in history), default=None),
        offset=offset,
        weight=weight,
        network=network,
        network_n=len(current),
        reason=reason,
    )
    rows = []
    for code, raw in own["raw"].items():
        calibrated = blended = None
        if offset is not None and weight is not None and network is not None:
            calibrated = _correct(raw, offset)
            blended = network + weight * (calibrated - network)
        rows.append(common | dict(department=code, raw=raw, calibrated=calibrated, blended=blended))
    audit = common | dict(
        sklearn=sklearn.__version__,
        C=phenology_models.C,
        epsilon=alert_calibration.EPSILON,
        penalty=PENALTY,
        min_cases=MIN_CASES,
        min_years=MIN_YEARS,
        local_fit=own,
        history=history,
        networks={
            str(y): dict(excluded=b["excluded"], fits=b["fits"], mean=means.get(y))
            for y, b in networks.items()
        },
    )
    return rows, audit


def replay(folds: list[Data]) -> tuple[list[Data], list[Data]]:
    """Predict without any access to the held-out outcomes or to later observations."""
    batches: dict[tuple[int, int], dict[str, Data]] = {}
    for fold in folds:
        horizon = fold["horizon"]
        wine_models._validate(fold, "weather", wine_models._features("weather", horizon))
        cutoff = date.fromisoformat(fold["as_of"])
        batch = batches.setdefault((cutoff.year, horizon), {})
        if fold["region"] in batch:
            raise ValueError("Ajustement régional dupliqué.")
        batch[fold["region"]] = fold

    @cache
    def peers(year: int, horizon: int, region: str) -> Data:
        return _peers(batches[year, horizon], region)

    predictions, audits = [], []
    for (year, horizon), batch in sorted(batches.items()):
        for region, fold in sorted(batch.items()):
            # The validated training rows already enforce the N−2 lag, version
            # availability and geographic holdout. Never infer labels from test rows.
            prior = sorted({r["year"] for r in fold["train"] if (r["year"], horizon) in batches})
            networks = {y: peers(y, horizon, region) for y in [*prior, year]}
            rows, audit = _issue(fold, year, networks)
            predictions.extend(rows)
            audits.append(audit)
    return predictions, audits
