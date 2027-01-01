"""Co-located environmental filters and out-of-year comparisons with reported yields."""

from typing import Any

import numpy as np
from numpy.typing import NDArray

from orbitrisk.timeseries.climate_shift import PROFILES, YEARS
from orbitrisk.timeseries.earth_shift import _fit

Data = dict[str, Any]
Values = NDArray[np.float64]
Mask = NDArray[np.bool_]
PERIODS = (1991, 2005, 2015, 2025)
CAPS = (100, 200, 300, 400)
CLIMATE_MIN = 70
MIN_COVERAGE = 70
VINE = dict(ph=[5.5, 7.5], clay=[10, 35], slope=12)
SITE: dict[str, Data] = {
    "pinot": VINE,
    "wine": VINE,
    "potato": dict(ph=[5.0, 6.2], clay=[5, 25], slope=5),
    "carrot": dict(ph=[5.8, 6.8], clay=[5, 20], slope=5),
}
REFERENCE_YEARS = 5


def common(data: Data) -> Mask:
    """Hold location and area fixed for every scenario and every date."""
    valid = np.isfinite(np.stack([data[k] for k in ("ph", "clay", "elevation", "slope")])).all(
        axis=0
    )
    for k in ("long", "short", "rain", "gap_long", "gap_short", "crop"):
        valid &= np.isfinite(data[k]).all(axis=0)
    return np.asarray(valid, dtype=bool)


def signals(data: Data, profile: str) -> tuple[Values, Values, Mask, Mask]:
    """Apply non-linear criteria before any spatial aggregation."""
    rule = SITE[profile]
    p = PROFILES[profile]
    temperature = _fit(data[p["season"]], p["low"], p["high"], 4)
    precipitation = _fit(data["rain"], p["dry"], p["wet"], 400)
    scores = p["weight"] * temperature + (100 - p["weight"]) * precipitation
    soil = np.ones(data["ph"].shape, dtype=bool)
    for key in ("ph", "clay"):
        low, high = rule[key]
        soil &= (data[key] >= low) & (data[key] <= high)
    return scores, data["gap_" + p["season"]], soil, soil & (data["slope"] <= rule["slope"])


def screens(scores: Values, gap: Values, soil: Mask, site: Mask) -> Mask:
    """For each decade, successively filter the same half-degree pixels."""
    periods = []
    for year in PERIODS:
        end = YEARS.index(year) + 1
        window = slice(end - 10, end)
        climate = scores[window].mean(axis=0).round(10) >= CLIMATE_MIN
        settled = climate & site
        water = gap[window].mean(axis=0).round(10)
        periods.append(
            np.stack(
                [climate, climate & soil, settled, *(settled & (water <= cap) for cap in CAPS)]
            )
        )
    return np.stack(periods)


def _records(
    data: Data,
    valid: Mask,
    signals_in: tuple[Values, Values, Mask, Mask],
    observations: dict[tuple[str, int], float],
) -> list[Data]:
    """Use administrative overlaps, not a crop mask or the department's central cell."""
    scores, gap, _, site = signals_in
    rows = []
    for department in data["departments"]:
        code = department["code"]
        retained = [(i, w) for i, w in department["pixels"] if valid[i]]
        if not retained:
            continue
        ids, weights = zip(*retained, strict=True)
        coverage = 100 * sum(weights) / department["area"]
        # Reprojection of clipped edges can add a small numerical excess.
        if coverage > 100.001:
            raise ValueError("Surface départementale comptée plusieurs fois.")
        coverage = min(coverage, 100.0)
        if coverage < MIN_COVERAGE:
            continue
        x = scores[:, ids]
        d = gap[:, ids]
        # Share of land with suitable fixed conditions modulates exposure to each year's climate.
        signals = np.stack([x, d, x * site[list(ids)], d * site[list(ids)]])
        series = np.average(signals, weights=weights, axis=2).T
        for year in range(2015, 2026):
            observed = observations.get((code, year))
            history = [
                observations.get((code, y), np.nan) for y in range(year - REFERENCE_YEARS, year)
            ]
            baseline = float(np.mean(history))
            if observed is None or not np.isfinite(baseline) or baseline <= 0:
                continue
            j = YEARS.index(year)
            anomalies = series[j] - series[j - REFERENCE_YEARS : j].mean(axis=0)
            rows.append(
                dict(
                    code=code,
                    name=department["name"],
                    year=year,
                    coverage=coverage,
                    baseline=baseline,
                    actual=observed,
                    deviation=100 * (observed / baseline - 1),
                    score=float(series[j, 0]),
                    gap=float(series[j, 1]),
                    x=anomalies.tolist(),
                )
            )
    return rows


def replay(rows: list[Data]) -> list[Data]:
    """Expanding annual folds. Only training years set the scales, weights and intercept."""
    out = []
    for year in range(2020, 2026):
        train = [r for r in rows if r["year"] < year]
        test = [r.copy() for r in rows if r["year"] == year]
        if len(train) < 30 or not test:
            continue
        y = np.array([r["deviation"] for r in train])
        for method, n in (("climate", 1), ("water", 2), ("terrain", 4)):
            x = np.array([r["x"][:n] for r in train])
            center = x.mean(axis=0)
            scale = x.std(axis=0)
            scale[scale < 1e-8] = 1
            z = (x - center) / scale
            # Fixed ridge penalty, chosen without ranking the evaluation seasons.
            coef = np.linalg.solve(z.T @ z + 10 * np.eye(n), z.T @ (y - y.mean()))
            for row in test:
                change = y.mean() + ((row["x"][:n] - center) / scale) @ coef
                row[method] = float(row["baseline"] * max(0.0, 1 + change / 100))
        for row in test:
            row["train"] = len(train)
            out.append(row)
    return out


def evaluate(
    data: Data,
    valid: Mask,
    features: tuple[Values, Values, Mask, Mask],
    observations: dict[tuple[str, int], float],
) -> Data:
    rows = replay(_records(data, valid, features, observations))
    if not rows:
        raise ValueError("Aucune récolte comparable.")

    def metric(group: list[Data]) -> Data:
        return dict(
            n=len(group),
            departments=len({r["code"] for r in group}),
            **{
                k: float(np.mean([abs(r[k] - r["actual"]) for r in group]))
                for k in ("baseline", "climate", "water", "terrain")
            },
        )

    return dict(
        rows=rows,
        summary=metric(rows),
        annual=[
            dict(year=y, **metric([r for r in rows if r["year"] == y]))
            for y in sorted({r["year"] for r in rows})
        ],
    )
