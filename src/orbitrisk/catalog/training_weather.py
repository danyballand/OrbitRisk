"""Monthly TerraClimate observations for the metropolitan training panel.

Each native cell contributes only its area inside the department. The four
measures share a monthly spatial mask, including along coasts. Missing support
is explicit and no minimum coverage or crop-specific filter is applied here.
"""

from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray
from pyproj import Transformer
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog import atlas_weather

FIRST, LAST = 2009, 2025
# Nominal tile edges in native grid steps. Each variable request contains
# 150 × 100 × 204 = 3,060,000 values, below the NCSS client limit.
WEST, NORTH = -160, 1536
WIDTH, HEIGHT = 150, 100
COLUMNS, ROWS = 3, 3
OFFSET = atlas_weather.OFFSET
FIELDS = ("temp", "rain", "deficit", "solar")
EQUAL_AREA = Transformer.from_crs(4326, 6933, always_xy=True)


def _cells(left: int, top: int) -> NDArray[np.object_]:
    row, col = np.indices((HEIGHT, WIDTH))
    x, y = left + col, top - row
    return np.asarray(
        shapely.box(
            x / 30 + OFFSET,
            (y - 1) / 30 + OFFSET,
            (x + 1) / 30 + OFFSET,
            y / 30 + OFFSET,
        )
    ).ravel()


def _weights(
    zone: BaseGeometry, cells: NDArray[np.object_]
) -> tuple[NDArray[np.intp], NDArray[np.float64]]:
    shapely.prepare(zone)
    indices = np.flatnonzero(shapely.intersects(zone, cells))
    pieces = cells[indices]
    edge = ~shapely.contains(zone, pieces)
    pieces[edge] = shapely.intersection(zone, pieces[edge])
    projected = shapely.transform(
        pieces, lambda xy: np.column_stack(EQUAL_AREA.transform(xy[:, 0], xy[:, 1]))
    )
    areas = np.asarray(shapely.area(projected), dtype=np.float64)
    keep = areas > 0
    return indices[keep], areas[keep]


def collect(zones: dict[str, BaseGeometry], *, soil_only: bool = False) -> dict[str, Any]:
    """Return all department/month pairs, including months without usable cells."""
    fields = ("soil_mm",) if soil_only else FIELDS
    bounds = shapely.box(
        WEST / 30 + OFFSET,
        (NORTH - ROWS * HEIGHT) / 30 + OFFSET,
        (WEST + COLUMNS * WIDTH) / 30 + OFFSET,
        NORTH / 30 + OFFSET,
    )
    if not zones or any(
        not zone.is_valid or zone.area <= 0 or not bounds.covers(zone) for zone in zones.values()
    ):
        raise ValueError("Contour départemental vide, invalide ou hors des tuiles métropolitaines.")

    departments = sorted(zones)
    months = (LAST - FIRST + 1) * 12
    area = np.zeros(len(departments))
    covered = np.zeros((len(departments), months))
    sums = np.zeros((len(departments), months, len(fields)))
    meta: dict[str, Any] = dict(
        start=FIRST,
        end=LAST,
        resolution_degrees=1 / 30,
        center_offset_degrees=dict(lon=OFFSET, lat=OFFSET),
        units=dict(
            temp="°C", rain="mm/month", deficit="mm/month", solar="kWh/m²/day", coverage="%"
        ),
        method=(
            "Moyennes mensuelles pondérées par surface de maille dans le département "
            "(EPSG:6933). Couverture commune aux quatre mesures en % de la surface totale. "
            "Température (tmin + tmax) / 2 et rayonnement journalier moyen srad × 0,024."
        ),
        requests=[],
    )
    if soil_only:
        meta.update(
            units=dict(soil_mm="mm", coverage="%"),
            method=(
                "Stock hydrique modélisé, moyenne des mailles valides pondérées par "
                "leur surface dans le département (EPSG:6933)."
            ),
        )
    for row in range(ROWS):
        for col in range(COLUMNS):
            left, top = WEST + col * WIDTH, NORTH - row * HEIGHT
            cells = _cells(left, top)
            tile = shapely.box(*shapely.total_bounds(cells))
            weights = {
                i: _weights(zones[code], cells)
                for i, code in enumerate(departments)
                if tile.intersects(zones[code])
            }
            if not any(len(indices) for indices, _ in weights.values()):
                continue
            args = (left / 30, top / 30, WIDTH, HEIGHT, FIRST, LAST, lambda _: None)
            if soil_only:
                weather = atlas_weather._read(*args, (("soil", "soil_mm"),))
            else:
                weather = atlas_weather.grid(*args)
                sun = atlas_weather.solar(*args)
                weather["solar"] = sun["solar"]
                weather["requests"].extend(sun["requests"])
            meta.update(source=weather["source"], url=weather["url"])
            meta["requests"].extend(weather["requests"])
            layers = [weather[key].reshape(months, -1) for key in fields]
            for i, (indices, areas) in weights.items():
                values = [layer[:, indices] for layer in layers]
                valid = np.logical_and.reduce([np.isfinite(v) for v in values])
                area[i] += areas.sum()
                covered[i] += (valid * areas).sum(axis=1)
                # Combine numerators across tiles before dividing by valid area.
                for j, v in enumerate(values):
                    sums[i, :, j] += (np.where(valid, v, 0) * areas).sum(axis=1)
    if np.any(area <= 0):
        raise ValueError("Aucune surface de maille dans un département.")
    if "solar" in fields:
        sums[:, :, fields.index("solar")] *= 0.024
    records = []
    for i, code in enumerate(departments):
        for t, support in enumerate(covered[i]):
            records.append(
                dict(
                    department=code,
                    year=FIRST + t // 12,
                    month=t % 12 + 1,
                    coverage=round(float(100 * support / area[i]), 6),
                    **{
                        key: round(float(sums[i, t, j] / support), 6) if support else None
                        for j, key in enumerate(fields)
                    },
                )
            )
    return dict(meta=meta, records=records)
