"""Matched pre-harvest yield estimates with fixed linear and nonlinear specifications."""

from datetime import date
from math import isfinite
from operator import itemgetter
from typing import Any

import numpy as np
from numpy.typing import NDArray

from orbitrisk.timeseries import preharvest, season_climate

Data = dict[str, Any]
Matrix = NDArray[np.float64]
ANOMALY = preharvest.WATER + season_climate.COLUMNS
INTERACTION = ("temp_anomaly_c", "rain_anomaly_mm")
OUTCOMES = {"actual", "observed", "delta", "drop", "yield_ha", "change", "release"}


def _linear(extra: list[str]) -> dict[str, list[str]]:
    if len(set(ANOMALY + extra)) != len(ANOMALY) + len(extra) or not OUTCOMES.isdisjoint(extra):
        raise ValueError("Variable dupliquée ou résultat utilisé comme prédicteur.")
    specs = {"water": preharvest.WATER, "anomaly": ANOMALY}
    soil = ANOMALY + [name for name in extra if name != "moisture"]
    if len(soil) > len(ANOMALY):
        specs["soil"] = soil
    if "moisture" in extra:
        specs["satellite"] = soil + ["moisture"]
    return specs


def methods(extra: list[str]) -> list[str]:
    return ["baseline", *_linear(extra), "nonlinear"]


def _check(
    train: list[Data], tests: list[Data], cutoff: date, region: str, excluded: set[str]
) -> None:
    seen = set()
    for learning, rows in ((True, train), (False, tests)):
        for row in rows:
            key = row["code"], row["year"]
            if (
                key in seen
                or not row["code"]
                or not row["station"]
                or not row["region"]
                or type(row["year"]) is not int
                or not row["available"]
                or date.fromisoformat(row["available"]) >= cutoff
                or isinstance(row["base"], bool)
                or not isfinite(row["base"])
                or row["base"] <= 0
            ):
                raise ValueError("Doublon, référence invalide ou édition tardive.")
            if learning:
                if (
                    row["year"] > cutoff.year - 2
                    or row["region"] == region
                    or row["station"] in excluded
                    or isinstance(row["delta"], bool)
                    or not isfinite(row["delta"])
                    or row["delta"] < -100
                ):
                    raise ValueError("Cible invalide ou fuite de région, station ou campagne.")
            elif (
                row["year"] != cutoff.year
                or row["region"] != region
                or not OUTCOMES.isdisjoint(row)
                or not OUTCOMES.isdisjoint(row["x"])
            ):
                raise ValueError("Cible ou territoire incompatible avec le test.")
            seen.add(key)


def _basis(values: Matrix, knots: Matrix, columns: list[str]) -> Matrix:
    # Each absolute deviation allows a slope change at the training mean.
    deviations = values - knots
    t, r = (columns.index(name) for name in INTERACTION)
    product = deviations[:, t] * deviations[:, r]
    return np.column_stack((values, np.abs(deviations), product))


def issue(
    train: list[Data],
    tests: list[Data],
    cutoff: date,
    region: str,
    excluded: set[str],
    extra: list[str],
) -> tuple[Data, Data]:
    """Estimate native-unit yields on common folds, without seeing the test outcomes."""
    if cutoff.day != 1 or cutoff.month not in preharvest.MONTHS:
        raise ValueError("Échéance inconnue.")
    linear = _linear(extra)
    columns = max(linear.values(), key=len)
    try:
        # Keep test stations out even if a caller omitted one from the region-wide list.
        held = excluded.union(row["station"] for row in tests)
        _check(train, tests, cutoff, region, held)
        features = itemgetter(*columns)
        raw = [features(row["x"]) for row in train + tests]
        if any(isinstance(v, bool) for values in raw for v in values):
            raise ValueError("Un booléen ne peut pas remplacer une mesure.")
        matrix = np.asarray(raw)
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Exemple incomplet ou valeur invalide.") from exc
    if matrix.dtype.kind not in "iuf" or matrix.ndim > 2 or not np.isfinite(matrix).all():
        raise ValueError("Indicateur manquant ou non fini.")
    matrix = matrix.astype(float, copy=False)
    years = sorted({row["year"] for row in train})
    audit: Data = dict(
        n=len(train),
        years=years,
        latest=max((r["available"] for r in train), default=None),
        as_of=cutoff.isoformat(),
        region=region,
        excluded=sorted(held),
        penalty=preharvest.PENALTY,
        columns=columns,
        models={},
    )
    if len(train) < preharvest.MIN_TRAIN or len(years) < 2 or not tests:
        return {}, audit

    x, targets = matrix[: len(train)], matrix[len(train) :]
    y = np.array([r["delta"] for r in train], dtype=float)
    out = {r["code"]: {"baseline": float(r["base"])} for r in tests}
    audit["models"]["baseline"] = {"change": 0.0}
    for method in [*linear, "nonlinear"]:
        if method == "nonlinear":
            low, high, knots = x.min(axis=0), x.max(axis=0), x.mean(axis=0)
            fit_x = _basis(x, knots, columns)
            predict_x = _basis(np.clip(targets, low, high), knots, columns)
            spec = dict(
                minimum=low.tolist(),
                maximum=high.tolist(),
                knots=knots.tolist(),
                interaction=list(INTERACTION),
            )
        else:
            n = len(linear[method])
            fit_x, predict_x = x[:, :n], targets[:, :n]
            spec = {"width": n}
        delta, params = preharvest._ridge(fit_x, y, predict_x)
        audit["models"][method] = spec | params
        for row, change in zip(tests, delta, strict=True):
            value = float(row["base"] * (1 + change / 100))
            if not isfinite(value):
                raise ValueError("Rendement estimé non fini.")
            out[row["code"]][method] = max(0.0, value)
    return out, audit
