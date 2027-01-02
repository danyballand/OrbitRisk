"""Issue wine yield estimates without current outcomes, then score frozen predictions."""

from datetime import date
from math import isfinite
from statistics import fmean
from typing import Any

import numpy as np
from numpy.typing import NDArray

from orbitrisk.timeseries import dated, wine_hazards

Data = dict[str, Any]
Matrix = NDArray[np.float64]
YEARS = tuple(range(2021, 2026))
MONTHS = (5, 6, 7)
PENALTY = 10.0
MIN_TRAIN = 10
THERMAL = ["frost_days", "late_frost", "heat_days", "heat_spell"]
WATER = THERMAL + ["dry_days", "dry_spell", "heavy_days", "peak5_mm", "hot_dry_days"]
FEATURES = {
    "baseline": [],
    "thermal": THERMAL,
    "water": WATER,
    "satellite": WATER + ["ndvi", "ndmi"],
}
PANELS = {"station": list(FEATURES)[:-1], "image": list(FEATURES)}


def reference(records: dict[int, Data], year: int, cutoff: date) -> list[Data]:
    """The five most recent usable editions in an eight-year window at issue time."""
    if year > cutoff.year:
        raise ValueError("Campagne future.")
    result = []
    for y in range(year - 1, year - 9, -1):
        row = records.get(y)
        if not row or not dated.known(row.get("available"), date(y, 1, 1), cutoff):
            continue
        if row["value"] is None or not row["area"] or row["area"] <= 0:
            continue
        if row["year"] != y or not isfinite(row["value"]) or row["value"] < 0:
            raise ValueError("Rendement historique invalide.")
        result.append(row.copy())
        if len(result) == 5:
            break
    return result[::-1] if len(result) == 5 and result[0]["year"] >= year - 3 else []


def optical(shots: list[Data], year: int, cutoff: date) -> list[Data]:
    """One fixed square. Dates with no verified edition never enter the mean."""
    selected = []
    halves = set()
    for shot in shots:
        if not shot["date"]:
            continue
        observed = date.fromisoformat(shot["date"])
        half = 1 if observed.day <= 15 else 2
        if (observed.year, observed.month) != (year, cutoff.month - 2) or year > cutoff.year:
            raise ValueError("Acquisition en dehors du mois attendu.")
        if not dated.known(shot.get("available"), observed, cutoff):
            continue
        if half in halves or shot["half"] != half or not shot["scene_id"]:
            raise ValueError("Créneau satellite non valide ou dupliqué.")
        halves.add(half)
        n = shot["valid_pixels"]
        if type(n) is not int or shot["pixels"] != 16384 or not 0 <= n <= 16384:
            raise ValueError("Couverture du carré incompatible.")
        if n / 16384 < 0.6:
            continue
        if any(
            type(shot[k]) not in (int, float) or not -1 <= shot[k] <= 1 for k in ("ndvi", "ndmi")
        ):
            raise ValueError("Indice satellite invalide.")
        selected.append(
            {k: shot[k] for k in ("date", "available", "scene_id", "ndvi", "ndmi", "valid_pixels")}
        )
    return sorted(selected, key=lambda s: s["date"])


def weather(raw: Data, cutoff: date) -> Data | None:
    if (
        raw["year"] > cutoff.year
        or raw["horizon"] != cutoff.month
        or cutoff.month not in MONTHS
        or cutoff.day != 1
    ):
        raise ValueError("Échéance météo incompatible.")
    through = date(raw["year"], cutoff.month - 1, 1).toordinal() - 1
    if not dated.known(raw.get("available"), date.fromordinal(through), cutoff):
        return None
    measured = wine_hazards.measure(raw)
    if not measured["observed"]:
        return None
    return dict(
        x=measured["observed"]["x"],
        available=raw["available"],
        through=measured["observed"]["through"],
        temp_pct=measured["temp_pct"],
        rain_pct=measured["rain_pct"],
    )


def _ridge(x: Matrix, y: Matrix, target: Matrix) -> tuple[Matrix, Data]:
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-8] = 1
    z = (x - center) / scale
    coef = np.linalg.solve(z.T @ z + PENALTY * np.eye(x.shape[1]), z.T @ (y - y.mean()))
    return y.mean() + (target - center) / scale @ coef, dict(
        center=center.tolist(), scale=scale.tolist(), coef=coef.tolist(), intercept=float(y.mean())
    )


def _estimate(rows: list[Data], tests: list[Data], method: str) -> tuple[list[Data], Data]:
    columns = FEATURES[method]
    years = np.array([r["year"] for r in rows])
    y = np.array([r["delta"] for r in rows], dtype=float)
    residuals = y.copy()
    fit: Data = {}
    if columns:
        x = np.array([[r["x"][k] for k in columns] for r in rows], dtype=float)
        values = np.array([[r["x"][k] for k in columns] for r in tests], dtype=float)
        pred, fit = _ridge(x, y, values)
        # Historical dispersion only. Refit normalization inside each withheld year.
        for year in np.unique(years):
            held = years == year
            excluded, _ = _ridge(x[~held], y[~held], x[held])
            residuals[held] -= excluded
    else:
        pred = np.zeros(len(tests))
    lo, hi = np.quantile(residuals, [0.1, 0.9])
    estimates = []
    for row, delta in zip(tests, pred, strict=True):
        base = row["base"]

        def level(change: float, mean: float = base) -> float:
            return float(mean * max(0.0, 1 + change / 100))

        estimates.append(
            dict(
                value=level(delta),
                change=float(max(-100, delta)),
                low=level(delta + lo),
                high=level(delta + hi),
                risk=float(np.mean(delta + residuals <= -10)),
            )
        )
    return estimates, fit | dict(errors=residuals.tolist())


def issue(
    train: list[Data], tests: list[Data], cutoff: date, region: str, excluded: set[str], panel: str
) -> tuple[Data, Data]:
    """All candidates for a department share exactly the same fitting sample."""
    if panel not in PANELS or cutoff.day != 1 or cutoff.month not in MONTHS:
        raise ValueError("Échéance inconnue.")
    cols = FEATURES[PANELS[panel][-1]]
    seen = set()
    for part, rows in [("train", train), ("test", tests)]:
        for r in rows:
            key = r["code"], r["year"]
            if (
                key in seen
                or not r["available"]
                or date.fromisoformat(r["available"]) >= cutoff
                or r["base"] <= 0
                or not isfinite(r["base"])
                or not all(isfinite(r["x"][k]) for k in cols)
            ):
                raise ValueError("Doublon, valeur invalide ou édition tardive.")
            if part == "train":
                if (
                    r["year"] > cutoff.year - 2
                    or r["region"] == region
                    or r["station"] in excluded
                    or not isfinite(r["delta"])
                ):
                    raise ValueError("Fuite de région, station ou campagne.")
            elif (
                r["region"] != region
                or r["year"] != cutoff.year
                or {"delta", "actual", "observed"} & r.keys()
            ):
                raise ValueError("Cible ou territoire incompatible avec le test.")
            seen.add(key)
    years = sorted({r["year"] for r in train})
    meta: Data = dict(
        n=len(train), years=years, latest=max((r["available"] for r in train), default=None)
    )
    models: dict[str, Data] = {}
    audit = meta | dict(
        as_of=cutoff.isoformat(),
        region=region,
        excluded=sorted(excluded),
        panel=panel,
        examples=train,
        models=models,
    )
    out: Data = {}
    if len(train) < MIN_TRAIN or len(years) < 2 or not tests:
        return out, audit
    for method in PANELS[panel]:
        results, params = _estimate(train, tests, method)
        models[method] = params
        for row, result in zip(tests, results, strict=True):
            out.setdefault(row["code"], dict(**meta, predictions={}))["predictions"][method] = (
                result
            )
    return out, audit


def score(rows: list[Data], panel: str) -> Data:
    emitted = [r for r in rows if r[panel]["predictions"]]
    valid = [r for r in emitted if r["actual"] is not None]
    scores = {}
    for method in PANELS[panel]:
        if not valid:
            break
        estimates = [r[panel]["predictions"][method] for r in valid]
        pairs = list(zip(valid, estimates, strict=True))
        errors = [p["value"] - r["actual"] for r, p in pairs]
        scores[method] = dict(
            mae=fmean(abs(v) for v in errors),
            bias=fmean(errors),
            brier=fmean((p["risk"] - r["drop"]) ** 2 for r, p in pairs),
            coverage=100 * fmean(p["low"] <= r["actual"] <= p["high"] for r, p in pairs),
        )
    return dict(
        possible=len(rows),
        emitted=len(emitted),
        n=len(valid),
        drops=sum(r["drop"] for r in valid),
        scores=scores,
    )


def summary(rows: list[Data], panel: str) -> Data:
    eligible = [r for r in rows if panel == "station" or r["square"]]
    sets = [
        {
            (r["code"], r["year"])
            for r in eligible
            if r["month"] == m and r[panel]["predictions"] and r["actual"] is not None
        }
        for m in MONTHS
    ]
    common = set.intersection(*sets)
    result = {}
    for month in MONTHS:
        group = [r for r in eligible if r["month"] == month]
        result[str(month)] = dict(
            all=score(group, panel),
            paired=score([r for r in group if (r["code"], r["year"]) in common], panel),
            annual={str(y): score([r for r in group if r["year"] == y], panel) for y in YEARS},
        )
    return result
