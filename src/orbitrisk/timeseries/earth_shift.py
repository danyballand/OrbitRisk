"""Climate profile scores and persistent changes on a fixed land grid."""

from typing import Any

import numpy as np
from numpy.typing import NDArray

from orbitrisk.timeseries.climate_shift import PROFILES
from orbitrisk.timeseries.climate_shift import SPAN as SPAN

Data = dict[str, Any]
Values = NDArray[np.float64]
Mask = NDArray[np.bool_]
WEIGHTS = (50, 70, 90)
THRESHOLD = 5.0


def _validate(grid: Data, season: str) -> tuple[Values, Values, Values, Values, Values, Values]:
    years = np.asarray(grid["years"])
    lat, lon, area, temp, rain = (
        np.asarray(grid[k], dtype=np.float64) for k in ("lat", "lon", "area", season, "rain")
    )
    land = np.asarray(grid.get("land", area), dtype=np.float64)
    if (
        years.ndim != 1
        or years.dtype.kind not in "iu"
        or years.size < 3 * SPAN
        or not np.all(np.diff(years.astype(np.int64)) == 1)
    ):
        raise ValueError("Il faut au moins trois décennies de saisons consécutives.")
    if (
        lat.ndim != 1
        or lon.ndim != 1
        or not lat.size
        or not lon.size
        or not np.all(np.abs(lat) < 90)
        or not np.all((lon >= -180) & (lon < 180))
        or not np.all(np.diff(lat) < 0)
        or not np.all(np.diff(lon) > 0)
        or (lon.size > 1 and not np.allclose(np.diff(lon), lon[1] - lon[0], rtol=0, atol=1e-8))
    ):
        raise ValueError("Axes de latitude ou de longitude incompatibles.")
    if (
        area.shape != (lat.size, lon.size)
        or land.shape != area.shape
        or temp.shape != (years.size, lat.size, lon.size)
        or rain.shape != temp.shape
        or not np.isfinite(area).all()
        or not np.isfinite(land).all()
        or np.any(area < 0)
        or np.any(land < area)
    ):
        raise ValueError("Grilles de surfaces ou de mesures incompatibles.")
    if np.any(np.abs(temp) > 100) or np.any(rain < 0) or np.isinf(rain).any():
        raise ValueError("Température ou précipitations hors limites.")
    return lat, lon, land, area, temp, rain


def _fit(series: Values, lower: float, upper: float, margin: float) -> Values:
    """Same interval penalties as the point study. Missing data stay missing."""
    distance = np.maximum(0, np.maximum(lower - series, series - upper))
    return np.maximum(0, 1 - distance / margin)


def _components(status: Values, wrap: bool) -> list[list[int]]:
    """Flood from each remaining signed cell. Only shared edges connect cells."""
    total, width = status.size, status.shape[1]
    left = status.flatten()
    components = []
    for seed in np.flatnonzero(np.abs(left) == 1).tolist():
        direction = left[seed]
        if direction == 0:
            continue
        left[seed] = 0
        cells = [seed]
        for i in cells:  # appended neighbours form the rest of the queue
            col = i % width
            neighbours = [i - width, i + width]
            if col or wrap:
                neighbours.append(i - 1 if col else i + width - 1)
            if col + 1 < width or wrap:
                neighbours.append(i + 1 if col + 1 < width else i - width + 1)
            for j in neighbours:
                if 0 <= j < total and left[j] == direction:
                    left[j] = 0
                    cells.append(j)
        components.append(sorted(cells))
    return components


def _zones(lat: Values, lon: Values, area: Values, status: Values, windows: Values) -> list[Data]:
    wrap = lon.size > 1 and bool(np.isclose((lon[1] - lon[0]) * lon.size, 360, rtol=0, atol=1e-8))
    start, end = windows[0].ravel(), windows[-1].ravel()
    zones: list[Data] = []
    for cells in _components(status, wrap):
        weights = area.ravel()[cells]
        baseline = float(np.average(start[cells], weights=weights))
        recent = float(np.average(end[cells], weights=weights))
        # Choose a member near the spherical centroid, even across the date line.
        rows, cols = np.divmod(cells, lon.size)
        phi, lam = np.radians(lat[rows]), np.radians(lon[cols])
        xyz = np.column_stack((np.cos(phi) * np.cos(lam), np.cos(phi) * np.sin(lam), np.sin(phi)))
        center = cells[int(np.argmax(xyz @ (weights @ xyz)))]
        zones.append(
            dict(
                direction=int(status.flat[center]),
                cells=cells,
                area=float(weights.sum()),
                baseline=baseline,
                recent=recent,
                change=recent - baseline,
                center=center,
            )
        )
    # Stable ties follow the first cell in north-to-south, west-to-east order.
    zones.sort(key=lambda zone: zone["area"], reverse=True)
    return [dict(id=i, **zone) for i, zone in enumerate(zones, 1)]


def _summary(land: Values, area: Values, status: Values, windows: Values, slope: Values) -> Data:
    valid = np.isfinite(status)

    def totals(mask: Mask) -> Data:
        return dict(count=int(mask.sum()), area=float(area[mask].sum()))

    def mean(values: Values) -> float | None:
        if not valid.any():
            return None
        return float(np.average(values[valid], weights=area[valid]))

    return dict(
        land=dict(count=int((land > 0).sum()), area=float(land.sum())),
        valid=totals(valid),
        missing=dict(
            count=int(((land > 0) & ~valid).sum()),
            area=float((land - np.where(valid, area, 0)).sum()),
        ),
        gain=totals(status == 1),
        loss=totals(status == -1),
        other=totals(status == 0),
        baseline=mean(windows[0]),
        recent=mean(windows[-1]),
        change=mean(windows[-1] - windows[0]),
        slope=mean(slope),
    )


def analyze(grid: Data, profile: str) -> Data:
    """Compare like-for-like annual scores on [season, north-to-south row, west-to-east column]."""
    if profile not in PROFILES:
        raise ValueError("Profil climatique inconnu.")
    p = PROFILES[profile]
    lat, lon, land, area, temp, rain = _validate(grid, p["season"])
    valid = (area > 0) & np.isfinite(temp).all(axis=0) & np.isfinite(rain).all(axis=0)
    heat = _fit(temp, p["low"], p["high"], 4)
    water = _fit(rain, p["dry"], p["wet"], 400)
    # A missing season removes the entire cell from every window and sensitivity check.
    heat[:, ~valid] = np.nan

    def scores(weight: int) -> Values:
        return weight * heat + (100 - weight) * water

    annual = scores(p["weight"])
    windows = np.lib.stride_tricks.sliding_window_view(annual, SPAN, axis=0).mean(axis=-1)
    # OLS on annual scores (not overlapping windows), expressed in points per decade.
    time = np.arange(len(annual), dtype=np.float64)
    time -= time.mean()
    slope = (annual * time[:, None, None]).sum(axis=0) * (10 / (time @ time))

    changes: dict[int, Values] = {}
    checks: list[Values] = []
    for w in WEIGHTS:
        weighted = annual if w == p["weight"] else scores(w)
        baseline = weighted[:SPAN].mean(axis=0)
        changes[w] = weighted[-SPAN:].mean(axis=0) - baseline
        checks.extend((changes[w], weighted[-2 * SPAN : -SPAN].mean(axis=0) - baseline))
    low, high = np.min(checks, axis=0), np.max(checks, axis=0)
    # Keep equality at the inclusive boundary despite floating-point arithmetic.
    status = np.where(valid, 0.0, np.nan)
    status[low.round(12) >= THRESHOLD] = 1
    status[high.round(12) <= -THRESHOLD] = -1
    return dict(
        annual=annual,
        windows=windows,
        slope=slope,
        previous=windows[-SPAN - 1],
        change=changes[70],
        change50=changes[50],
        change90=changes[90],
        low=low,
        high=high,
        status=status,
        zones=_zones(lat, lon, area, status, windows),
        summary=_summary(land, area, status, windows, slope),
    )
