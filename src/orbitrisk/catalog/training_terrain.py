"""Static, area-weighted Copernicus GLO-90 references for French departments.

The native lattice changes width at 50° N. Pool sums with WGS84 area weights
rather than averaging sample counts or individual tile means. As in the
Atlas, only land points with a complete 3×3 Horn neighbourhood in their
own tile contribute to elevation, slope and exposure.
"""

import hashlib
from typing import Any

import numpy as np
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog import atlas_terrain as dem
from orbitrisk.catalog.harvest import DEPARTMENTS

_BOUNDS = (-6, 40, 10, 52)


def collect(zones: dict[str, BaseGeometry]) -> dict[str, Any]:
    """Rasterize all intersecting departments together, processing one tile at a time."""
    extent = box(*_BOUNDS)
    if (
        not zones
        or not zones.keys() <= DEPARTMENTS
        or any(
            not geom.is_valid or geom.area <= 0 or not extent.covers(geom)
            for geom in zones.values()
        )
    ):
        raise ValueError("Contours départementaux incompatibles avec la grille du relief.")
    raw = dem._file("tileList.txt")
    inventory = set(raw.decode("ascii").split())
    if not inventory:
        raise ValueError("Inventaire du relief absent.")

    codes = sorted(zones)
    size = len(codes) + 1
    inside = np.zeros(size)
    covered = np.zeros(size)
    counts = np.zeros(size, dtype=np.int64)
    totals = {key: np.zeros(size) for key in ("elevation", "slope", "exposure")}
    tiles = []
    requests: list[dict[str, str]] = []
    left, bottom, right, top = _BOUNDS
    h = dem.HEIGHT
    for y in range(bottom, top):
        w = dem._width(y)
        lat = y + 1 - np.arange(h) / h
        dx, dy = dem._spacing(lat, w)
        weights = np.broadcast_to((dx * dy)[:, None], (h, w))
        for x in range(left, right):
            tile = box(x, y, x + 1, y + 1)
            shapes = [(zones[c], i) for i, c in enumerate(codes, 1) if tile.intersects(zones[c])]
            if not shapes:
                continue
            # GLO-90 retains northern and western point samples on degree boundaries.
            grid = from_origin(x - 0.5 / w, y + 1 + 0.5 / h, 1 / w, 1 / h)
            ids = rasterize(shapes, out_shape=(h, w), transform=grid, dtype="uint8")
            if not ids.any():
                continue
            inside += np.bincount(ids.ravel(), weights=weights.ravel(), minlength=size)
            prefix = dem._prefix(x, y)
            if prefix + "_DEM" not in inventory:
                # The inventory omits ocean tiles. Keep the coverage denominator.
                continue
            tiles.append(prefix)
            z = dem._surface(x, y, requests)
            slope, facing = dem._gradients(z, lat)
            valid = (ids > 0) & np.isfinite(slope)
            labels = ids[valid]
            area = weights[valid]
            counts += np.bincount(labels, minlength=size)
            covered += np.bincount(labels, weights=area, minlength=size)
            for key, values in (("elevation", z), ("slope", slope), ("exposure", facing)):
                totals[key] += np.bincount(labels, weights=area * values[valid], minlength=size)

    totals["exposure"] *= 100
    records = []
    for i, code in enumerate(codes, 1):
        records.append(
            dict(
                department=code,
                samples=int(counts[i]),
                coverage=round(float(100 * covered[i] / inside[i]), 6) if inside[i] else None,
                **{
                    key: round(float(values[i] / covered[i]), 6) if covered[i] else None
                    for key, values in totals.items()
                },
            )
        )
    meta = dict(
        source="Copernicus DEM GLO-90 · DSM 2021 · AWS",
        url=dem.URL,
        attribution=dem.ATTRIBUTION,
        inventory_url=dem.BUCKET + "tileList.txt",
        inventory_sha256=hashlib.sha256(raw).hexdigest(),
        tiles=tiles,
        requests=requests,
        resolution_m=90,
        vertical_datum="EGM2008",
        exposure_min_slope_deg=dem.MIN_SLOPE,
        exposure_half_angle_deg=dem.HALF_ANGLE,
        method=(
            "Modèle numérique de surface statique. Centres terrestres (WBM = 0) "
            "avec voisinage complet de Horn 3×3 dans la tuile. Moyennes et couverture "
            "pondérées par la surface de chaque maille native sur l’ellipsoïde WGS84."
        ),
        exposure_definition=(
            "Part de la surface valide orientée au sud ±60° sur une pente ≥ 2°, "
            "plats compris dans le dénominateur."
        ),
        units=dict(elevation="m", slope="°", exposure="%", coverage="%"),
    )
    return dict(meta=meta, records=records)
