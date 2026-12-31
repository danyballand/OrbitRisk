"""Measure categorical change on a fixed set of 10 m pixels."""

from typing import Any

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask, geometry_window, shapes
from rasterio.warp import transform_geom
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform

from orbitrisk.detection.landcover import GRID, ROOT, SOURCE, YEARS, verified_source

CLASSES = {"water": [1], "trees": [2], "vegetation": [2, 4, 5, 11], "built": [7]}
VALID = [1, 2, 4, 5, 7, 8, 9, 11]
PROJECT = Transformer.from_crs(4326, 32630, always_xy=True).transform


def editions() -> list[int]:
    return [y for y in YEARS if (ROOT / f"{y}.tif").is_file() and (ROOT / f"{y}.json").is_file()]


def stack(
    zone: BaseGeometry, years: list[int], *, manifest: dict[int, dict[str, object]] | None = None
) -> dict[str, Any]:
    if not years or not set(years) <= set(editions()):
        raise ValueError("Missing or inverted editions")
    projected = mapping(transform(PROJECT, zone))
    sources = []
    layers: list[np.typing.NDArray[np.uint8]] = []
    for year in years:
        path = ROOT / f"{year}.tif"
        with rasterio.open(path) as src:
            if src.transform != GRID or src.crs != "EPSG:32630":
                raise ValueError("Misaligned classification")
            if not layers:
                window = geometry_window(src, [projected], boundless=True)
                if window.width * window.height > 16_000_000:
                    raise ValueError("Area too large")
                affine = src.window_transform(window)
                inside = geometry_mask(
                    [projected],
                    out_shape=(int(window.height), int(window.width)),
                    transform=affine,
                    invert=True,
                )
                common = inside.copy()
            tile = src.read(1, window=window, boundless=True, fill_value=0)
        common &= np.isin(tile, VALID)
        layers.append(tile)
        sources.append(manifest[year] if manifest is not None else verified_source(path, year))
    if not common.any():
        raise ValueError("No comparable pixels")
    return dict(
        years=years, layers=layers, common=common, inside=inside, sources=sources, affine=affine
    )


def measure(zone: BaseGeometry, topic: str, start: int, end: int) -> dict[str, Any]:
    if start >= end:
        raise ValueError("Missing or inverted editions")
    data = stack(zone, list(range(start, end + 1)))
    years, common, inside = data["years"], data["common"], data["inside"]
    sources, affine = data["sources"], data["affine"]
    layers = [np.isin(tile, CLASSES[topic]) for tile in data["layers"]]
    series = [
        dict(year=y, value=int(np.count_nonzero(layer & common)) * 100)
        for y, layer in zip(years, layers, strict=True)
    ]
    gain = common & ~layers[0] & layers[-1]
    loss = common & layers[0] & ~layers[-1]
    excluded = inside & ~common
    codes = np.select([gain, loss, excluded], [1, 2, 3], 0).astype("uint8")
    features = []
    for geom, value in shapes(codes, mask=codes > 0, transform=affine):
        kind = ["", "gain", "loss", "excluded"][int(value)]
        features.append(
            dict(
                type="Feature",
                properties=dict(kind=kind),
                geometry=transform_geom(32630, 4326, geom, precision=8),
            )
        )
    return dict(
        type="FeatureCollection",
        features=features,
        metadata=dict(
            source=SOURCE,
            license="CC BY 4.0",
            method="io-lulc-annual-v02",
            assets=sources,
            classes=CLASSES[topic],
            series=series,
            unit="m²",
            compared_m2=int(common.sum()) * 100,
            excluded_m2=int(excluded.sum()) * 100,
            gain=int(gain.sum()) * 100,
            loss=int(loss.sum()) * 100,
        ),
    )
