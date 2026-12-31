"""Measure the same May acquisition over the entire window and annual RPG interiors."""

from functools import lru_cache
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pyproj import Transformer
from rasterio.enums import MergeAlg
from rasterio.features import rasterize
from rasterio.transform import Affine, array_bounds
from shapely import transform as project
from shapely.affinity import affine_transform
from shapely.geometry import box, shape
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog.parcel_imagery import SIZE

Data = dict[str, Any]
Grid = NDArray[np.float64]
BORDER = 10
MIN_PIXELS = 100
MIN_CLEAR = 0.7


@lru_cache(maxsize=12)
def _utm(epsg: int) -> Transformer:
    return Transformer.from_crs(2154, epsg, always_xy=True)


def _path(g: BaseGeometry, grid: Affine) -> str:
    """Compact display geometry in pixel-edge coordinates. Never used for measurement."""
    px = affine_transform(g.simplify(1.0), (~grid).to_shapely())
    parts = []
    for polygon in getattr(px, "geoms", (px,)):
        if polygon.geom_type != "Polygon":
            continue
        for ring in [polygon.exterior, *polygon.interiors]:
            points = " ".join(f"{x:.1f},{y:.1f}" for x, y in list(ring.coords)[:-1])
            parts.append("M" + points + "Z")
    return "".join(parts)


def interiors(parcels: list[Data], epsg: int, grid: Affine) -> tuple[list[Data], NDArray[np.int32]]:
    """One id per centre. Exclude ambiguous overlaps instead of assigning by input order."""
    frame = box(*array_bounds(SIZE, SIZE, grid))
    transformer = _utm(epsg)
    shapes = []
    selected = []

    def convert(points: Grid) -> Grid:
        return np.column_stack(transformer.transform(points[:, 0], points[:, 1]))

    for parcel in parcels:
        polygon = project(shape(parcel["geometry"]), convert)
        if not polygon.intersects(frame):
            continue
        # The edge of the satellite window is not a field boundary.
        inner = polygon.buffer(-BORDER).intersection(frame)
        if inner.is_empty or inner.area <= 0:
            continue
        selected.append(
            dict(id=parcel["id"], code=parcel["code"], crop=parcel["crop"], path=_path(inner, grid))
        )
        shapes.append((inner, len(selected)))
    labels = np.zeros((SIZE, SIZE), dtype=np.int32)
    if shapes:
        rasterize(shapes, out=labels, transform=grid)
        counts = rasterize(
            [(g, 1) for g, _ in shapes],
            out_shape=labels.shape,
            transform=grid,
            merge_alg=MergeAlg.add,
            dtype="uint16",
        )
        labels[counts > 1] = 0
    return selected, labels


def quality(total: int, pixels: int, clear: float) -> str | None:
    if total == 0:
        return "Aucun centre de pixel dans les parcelles après retrait des bords."
    if clear < MIN_CLEAR:
        return "Moins de 70 % de la zone est exploitable."
    if pixels < MIN_CLEAR * total:
        return "Moins de 70 % des pixels de la culture sont exploitables."
    if pixels < MIN_PIXELS:
        return "Moins de 100 pixels exploitables sur la culture."
    return None


def measure(
    values: Grid, labels: NDArray[np.int32], parcels: list[Data], crop: str
) -> tuple[Data, bytes]:
    """Pool valid pixels, not parcel averages. Missing measurements remain null."""
    observed = np.isfinite(values)
    clear = float(observed.mean())
    ids = np.array([False] + [p["crop"] == crop for p in parcels])
    mask = ids[labels]
    total = int(mask.sum())
    valid = observed & mask
    pixels = int(valid.sum())
    reason = quality(total, pixels, clear)
    fields = []
    if total:
        n = len(parcels) + 1
        counts = np.bincount(labels.ravel(), minlength=n)
        samples = np.bincount(labels[valid], minlength=n)
        sums = np.bincount(labels[valid], weights=values[valid], minlength=n)
        for i in np.flatnonzero(ids & (counts > 0)):
            field = parcels[i - 1]
            fields.append(
                dict(
                    id=field["id"],
                    code=field["code"],
                    path=field["path"],
                    total=int(counts[i]),
                    pixels=int(samples[i]),
                    ndvi=round(float(sums[i] / samples[i]), 6) if samples[i] else None,
                )
            )
    return dict(
        total=total,
        pixels=pixels,
        eligible=reason is None,
        reason=reason,
        clear_pct=round(100 * clear, 2),
        ndvi=round(float(values[observed].mean()), 6) if observed.any() else None,
        crop_ndvi=round(float(values[valid].mean()), 6) if pixels else None,
        parcels=fields,
    ), np.packbits(mask).tobytes()
