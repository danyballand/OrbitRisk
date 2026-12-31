"""Static SoilGrids references for metropolitan French departments.

Four adjacent WGS84 tiles share one regular lattice. Each centre counts
once, with its spherical area weight. These are topsoil predictions across
the whole department, not annual measurements or crop-specific samples.
"""

from typing import Any

import numpy as np
from rasterio.features import rasterize
from rasterio.transform import Affine
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog import atlas_soil
from orbitrisk.catalog.harvest import DEPARTMENTS

_PER_DEGREE = 150
_BOUNDS = (-6, 40, 10, 52)
_TILE_WIDTH = 8
_TILE_HEIGHT = 6


def collect(zones: dict[str, BaseGeometry]) -> dict[str, Any]:
    """Pool area-weighted sums across tiles before computing each mean."""
    extent = box(*_BOUNDS)
    if (
        not zones
        or not zones.keys() <= DEPARTMENTS
        or any(
            not geom.is_valid or geom.area <= 0 or not extent.covers(geom)
            for geom in zones.values()
        )
    ):
        raise ValueError("Contours départementaux incompatibles avec la grille SoilGrids.")

    codes = sorted(zones)
    # Index zero is outside the supplied administrative polygons.
    size = len(codes) + 1
    inside = np.zeros(size)
    covered = np.zeros(size)
    samples = np.zeros(size, dtype=np.int64)
    totals = {key: np.zeros(size) for key in atlas_soil.LAYERS}
    requests = []
    step = 1 / _PER_DEGREE
    width, height = _TILE_WIDTH * _PER_DEGREE, _TILE_HEIGHT * _PER_DEGREE
    shape = height, width
    left, bottom, right, top = _BOUNDS
    for north in range(top, bottom, -_TILE_HEIGHT):
        for west in range(left, right, _TILE_WIDTH):
            transform = Affine(step, 0, west, 0, -step, north)
            tile = box(west, north - _TILE_HEIGHT, west + _TILE_WIDTH, north)
            shapes = [(zones[c], i) for i, c in enumerate(codes, 1) if tile.intersects(zones[c])]
            if not shapes:
                continue
            ids = rasterize(shapes, out_shape=shape, transform=transform, dtype="uint8")
            if not ids.any():
                continue
            images = {}
            for key, layer in atlas_soil.LAYERS.items():
                url = atlas_soil._url(layer, transform, width, height)
                images[key], digest = atlas_soil._read(url, shape, transform)
                requests.append(dict(layer=key, url=url, sha256=digest))

            # Side 1 reuses Atlas validity checks and units at each individual centre.
            points = atlas_soil._means(images, ids > 0, side=1)
            valid = points["samples"] > 0
            latitude = north - (np.arange(height) + 0.5) * step
            weights = np.broadcast_to(np.cos(np.deg2rad(latitude))[:, None], shape)
            inside += np.bincount(ids.ravel(), weights=weights.ravel(), minlength=size)
            labels = ids[valid]
            w = weights[valid]
            samples += np.bincount(labels, minlength=size)
            covered += np.bincount(labels, weights=w, minlength=size)
            for key in totals:
                totals[key] += np.bincount(labels, weights=w * points[key][valid], minlength=size)

    records = []
    for i, code in enumerate(codes, 1):
        records.append(
            dict(
                department=code,
                samples=int(samples[i]),
                coverage=round(float(100 * covered[i] / inside[i]), 6) if inside[i] else None,
                **{
                    key: round(float(values[i] / covered[i]), 6) if covered[i] else None
                    for key, values in totals.items()
                },
            )
        )
    meta = dict(
        source="ISRIC · SoilGrids 2.0 · CC BY 4.0",
        url=atlas_soil.SOURCE,
        resolution_m=atlas_soil.RESOLUTION_M,
        depth_cm=[0, 5],
        sample_step_deg=step,
        bounds=list(_BOUNDS),
        method=(
            "Prédictions statiques sur toutes les surfaces départementales, sans masque agricole. "
            "Centres WGS84 communs aux cinq propriétés, moyennes et couverture pondérées "
            "par le cosinus de la latitude. La couverture rapporte la surface échantillonnée "
            "valide à celle de tous les centres dans le contour."
        ),
        units=dict(ph="pH", clay="%", sand="%", silt="%", soc="g/kg", coverage="%"),
        requests=requests,
    )
    return dict(meta=meta, records=records)
