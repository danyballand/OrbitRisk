"""One crop at a time, compare foreign-only ridge fits with a pooled control."""

from datetime import date
from math import isfinite
from numbers import Real
from typing import Any

import numpy as np
from numpy.typing import NDArray

Data = dict[str, Any]
Matrix = NDArray[np.float64]
METHODS = ("baseline", "drift", "weather", "specific", "pooled")
COLUMNS = ("temp_c", "rain_mm", "peak_c", "deficit_mm")
# Fixed hypotheses in the order of COLUMNS. Each crop gets the same model size.
INTERACTIONS = {
    "wheat": ((0, 1), (2, 3)),
    "maize": ((0, 3), (1, 2)),
    "rice": ((0, 2), (1, 3)),
    "soy": ((0, 3), (2, 3)),
    "potato": ((0, 1), (1, 2)),
}
MIN_COUNTRIES, MIN_YEARS, MIN_ROWS = 3, 3, 15
PENALTY = 10.0
CLIP = 3.0
DELTA_CLIP = 100.0
OUTCOMES = {
    "actual",
    "observed",
    "value",
    "delta",
    "drop",
    "yield_ha",
    "change",
    "release",
    "target",
}


def _day(stamp: str) -> date:
    result = date.fromisoformat(stamp)
    if result.isoformat() != stamp:
        raise ValueError("Date ISO attendue au format AAAA-MM-JJ.")
    return result


def _check(rows: list[Data], year: int, crop: str, *, training: bool) -> None:
    seen: set[tuple[str, int]] = set()
    for row in rows:
        iso, y = row["iso"], row["year"]
        if (
            row["crop"] != crop
            or type(y) is not int
            or not isinstance(iso, str)
            or len(iso) != 3
            or not (iso.isascii() and iso.isalpha() and iso.isupper())
            or (iso, y) in seen
        ):
            raise ValueError("Culture, année ou code ISO3 incompatible, ou doublon.")
        seen.add((iso, y))
        if training and y > year - 2:
            raise ValueError("Campagne d’apprentissage trop récente.")
        if not training and (y != year or not OUTCOMES.isdisjoint(row)):
            raise ValueError("Campagne incorrecte ou résultat dans les données de test.")
        issue_date = _day(row["as_of"])
        # A January harvest has a December issue in the previous calendar year.
        if (
            issue_date.day != 1
            or issue_date.year + (issue_date.month == 12) != y
            or _day(row["through"]) >= issue_date
        ):
            raise ValueError("Échéance incohérente ou météo postérieure à la fenêtre admise.")
        if not isinstance(row["x"], dict) or row["x"].keys() != set(COLUMNS):
            raise ValueError("Quatre anomalies météo sont attendues.")
        values = [row["base"], *row["x"].values()]
        if training:
            values.append(row["delta"])
        if (
            any(isinstance(v, bool) or not isinstance(v, Real) or not isfinite(v) for v in values)
            or row["base"] <= 0
            or (training and row["delta"] < -100)
        ):
            raise ValueError("Référence ou mesure invalide.")


def _z(values: Matrix, size: int) -> tuple[Matrix, Matrix, Matrix]:
    """The first size rows contain the entire and only training partition."""
    center = values[:size].mean(axis=0)
    scale = values[:size].std(axis=0)
    scale[scale < 1e-8] = 1.0
    return np.clip((values - center) / scale, -CLIP, CLIP), center, scale


def _fit(
    x: Matrix,
    y: Matrix,
    targets: Matrix,
    pairs: tuple[tuple[int, int], ...],
) -> tuple[Matrix, Data]:
    """Fit on clipped standard scores. Recenter after clipping to keep a free intercept."""
    n = len(y)
    z, center, scale = _z(np.vstack((x, targets)), n)
    if pairs:
        products = np.column_stack([z[:, i] * z[:, j] for i, j in pairs])
        effects, means, stdevs = _z(products, n)
        z = np.column_stack((z, effects))
        center, scale = np.r_[center, means], np.r_[scale, stdevs]
    offset = z[:n].mean(axis=0)
    design = z[:n] - offset
    coef = np.linalg.solve(
        design.T @ design + PENALTY * np.eye(z.shape[1]), design.T @ (y - y.mean())
    )
    intercept = y.mean() - offset @ coef
    return intercept + z[n:] @ coef, dict(
        columns=list(COLUMNS[: x.shape[1]]),
        interactions=[[COLUMNS[i], COLUMNS[j]] for i, j in pairs],
        center=center.tolist(),
        scale=scale.tolist(),
        coef=coef.tolist(),
        intercept=float(intercept),
    )


def issue(
    train: list[Data], tests: list[Data], year: int, crop: str
) -> tuple[dict[str, dict[str, float]], list[Data]]:
    """One row per country and harvest year. Only pooled may include local training yields."""
    if (
        type(year) is not int
        or not 1 <= year <= 9999
        or not isinstance(crop, str)
        or crop not in INTERACTIONS
    ):
        raise ValueError("Année ou culture inconnue.")
    try:
        _check(train, year, crop, training=True)
        _check(tests, year, crop, training=False)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            return _compare(train, tests, year, crop)
    except (KeyError, TypeError, OverflowError, FloatingPointError) as exc:
        raise ValueError("Données incomplètes ou valeurs non numériques hors limites.") from exc


def _compare(
    train: list[Data], tests: list[Data], year: int, crop: str
) -> tuple[dict[str, dict[str, float]], list[Data]]:
    predictions: dict[str, dict[str, float]] = {}
    audit = []
    countries = np.array([r["iso"] for r in train], dtype="U3")
    years = np.array([r["year"] for r in train], dtype=int)
    matrix = np.array([[r["x"][k] for k in COLUMNS] for r in train + tests], dtype=float)
    x, targets = matrix[: len(train)], matrix[len(train) :]
    y = np.clip(np.array([r["delta"] for r in train], dtype=float), -DELTA_CLIP, DELTA_CLIP)
    pairs = INTERACTIONS[crop]
    # The pooled control uses the same fit for every target in this crop and year.
    control: tuple[Matrix, Data] | None = None
    for i, test in enumerate(tests):
        iso = test["iso"]
        eligible = countries != iso
        sources = np.unique(countries[eligible]).tolist()
        campaigns = np.unique(years[eligible]).tolist()
        n = int(eligible.sum())
        models: Data = {}
        fold: Data = dict(
            iso=iso,
            year=year,
            crop=crop,
            n=n,
            countries=sources,
            years=campaigns,
            pooled_n=len(train),
            reason=None,
            models=models,
            penalty=PENALTY,
            clip=CLIP,
            delta_clip=DELTA_CLIP,
        )
        audit.append(fold)
        if n < MIN_ROWS or len(sources) < MIN_COUNTRIES or len(campaigns) < MIN_YEARS:
            fold["reason"] = "Moins de 15 exemples, de 3 pays étrangers ou de 3 campagnes."
            continue
        if control is None:
            control = _fit(x, y, targets, pairs)
        base = float(test["base"])
        models["baseline"] = {"change": 0.0}
        # A foreign intercept alone separates broad growth from the climate signal.
        drift = float(y[eligible].mean())
        models["drift"] = {"change": drift}
        result = {"baseline": base, "drift": base * max(0.0, 1 + drift / 100)}
        for method, width, interactions in (("weather", 2, ()), ("specific", 4, pairs)):
            change, models[method] = _fit(
                x[eligible, :width], y[eligible], targets[i : i + 1, :width], interactions
            )
            result[method] = float(base * max(0.0, 1 + change[0] / 100))
        changes, models["pooled"] = control
        result["pooled"] = float(base * max(0.0, 1 + changes[i] / 100))
        predictions[iso] = result
    return predictions, audit
