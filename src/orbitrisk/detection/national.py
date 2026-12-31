"""Remote 10 m windows, bounded memory and a small display grid per analysis."""

import hashlib
import math
from collections.abc import Callable
from contextlib import ExitStack
from typing import Any

import numpy as np
import rasterio
from numpy.typing import NDArray
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from shapely import transform
from shapely.geometry import box, mapping
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog.communes import ROOT
from orbitrisk.detection.cover_change import CLASSES, VALID
from orbitrisk.detection.landcover import SOURCE
from orbitrisk.geo.crs import best_utm_crs_for_geometry

URL = "https://ai4edataeuwest.blob.core.windows.net/io-lulc/io-annual-lulc-v02/"
BANDS = "CDEFGHJKLMNPQRSTUVWX"
Progress = Callable[[str], None]
Image = NDArray[np.uint8]


def tiles(zone: BaseGeometry) -> list[str]:
    west, south, east, north = zone.bounds
    if (
        west < -180
        or east > 180
        or south < -80
        or north > 84
        or east - west > 6
        or north - south > 6
    ):
        raise ValueError("Emprise incompatible avec la grille satellite. Réduisez la zone.")
    sources = []
    for col in range(int((west + 180) // 6), min(60, int((east + 180) // 6) + 1)):
        for row in range(int((south + 80) // 8), min(20, int((north + 80) // 8) + 1)):
            bounds = box(
                col * 6 - 180, row * 8 - 80, col * 6 - 174, row * 8 - 72 if row < 19 else 84
            )
            if zone.intersection(bounds).area > 0:
                sources.append(f"{col + 1:02d}{BANDS[row]}")
    if not sources:
        raise ValueError("Aucune tuile applicable.")
    return sources


class Windows:
    def __init__(self, context: ExitStack, epsg: int, sources: list[str]):
        self.context = context
        self.epsg = epsg
        self.sources = sources
        self.opened: dict[str, Any] = {}
        self.hashes: dict[str, str] = {}

    def read(self, year: int, x: int, y: int, width: int, height: int) -> Image:
        from planetary_computer import sign

        name = f"v02-{'_'.join(self.sources)}-{year}-{self.epsg}-{x}-{y}-{width}-{height}"
        path = ROOT / "windows" / f"{name}.npz"
        if path.exists():
            with np.load(path, allow_pickle=False) as data:
                tile: Image = data["tile"]
                digest = str(data["sha256"])
            if (
                tile.shape != (height, width)
                or hashlib.sha256(tile.tobytes()).hexdigest() != digest
            ):
                raise ValueError("Fenêtre locale incohérente.")
        else:
            tile = np.zeros((height, width), dtype="uint8")
            for src in self.sources:
                url = f"{URL}{src}_{year}0101-{year + 1}0101.tif"
                if url not in self.opened:
                    self.opened[url] = self.context.enter_context(rasterio.open(sign(url)))
                with WarpedVRT(
                    self.opened[url],
                    crs=f"EPSG:{self.epsg}",
                    transform=from_origin(x, y, 10, 10),
                    width=width,
                    height=height,
                    nodata=0,
                ) as vrt:
                    np.copyto(tile, vrt.read(1), where=tile == 0)
            digest = hashlib.sha256(tile.tobytes()).hexdigest()
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            with temp.open("wb") as stream:
                np.savez_compressed(stream, tile=tile, sha256=digest)
            temp.replace(path)
        self.hashes[name] = digest
        return tile


def counts(layers: list[Image], inside: NDArray[np.bool_], side: int) -> dict[str, Any]:
    valid = np.isin(np.arange(256), VALID)
    common = inside.copy()
    for layer in layers:
        common &= valid[layer]
    h, w = common.shape

    def reduce(mask: NDArray[np.bool_]) -> NDArray[np.int64]:
        result: NDArray[np.int64] = mask.reshape(h // side, side, w // side, side).sum(
            axis=(1, 3), dtype=np.int64
        )
        return result

    result = {"pixels": reduce(common)}
    for key, codes in CLASSES.items():
        lookup = np.isin(np.arange(256), codes)
        result[key] = np.stack([reduce(common & lookup[layer]) for layer in layers], axis=-1)
    return result


def project(zone: BaseGeometry, transformer: Transformer) -> BaseGeometry:
    return transform(
        zone, lambda coords: np.column_stack(transformer.transform(coords[:, 0], coords[:, 1]))
    )


def cover(zone: BaseGeometry, start: int, end: int, progress: Progress) -> dict[str, Any]:
    sources = tiles(zone)
    crs = best_utm_crs_for_geometry(zone)
    epsg = int(crs.to_epsg() or 0)
    projected = project(zone, Transformer.from_crs(4326, crs, always_xy=True))
    unproject = Transformer.from_crs(crs, 4326, always_xy=True)
    west, south, east, north = projected.bounds
    x0 = math.floor(west / 10) * 10
    y0 = math.ceil(north / 10) * 10
    width, height = math.ceil((east - x0) / 10), math.ceil((y0 - south) / 10)
    side = max(1, math.ceil(max(width, height) / 32))
    block = max(1, 2048 // side) * side
    years = list(range(start, end + 1))
    total = 0
    cells = []
    steps = math.ceil(width / block) * math.ceil(height / block)
    step = 0
    with (
        rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_MAX_RETRY="2",
            GDAL_HTTP_RETRY_DELAY="2",
            GDAL_HTTP_TIMEOUT="60",
        ),
        ExitStack() as context,
    ):
        windows = Windows(context, epsg, sources)
        for top in range(0, height, block):
            for left in range(0, width, block):
                step += 1
                w = min(block, math.ceil((width - left) / side) * side)
                h = min(block, math.ceil((height - top) / side) * side)
                x, y = x0 + left * 10, y0 - top * 10
                inside = geometry_mask(
                    [mapping(projected)],
                    out_shape=(h, w),
                    transform=from_origin(x, y, 10, 10),
                    invert=True,
                )
                if not inside.any():
                    continue
                total += int(inside.sum())
                layers = []
                for year in years:
                    progress(f"Sentinel-2 · {year} · bloc {step}/{steps}")
                    layers.append(windows.read(year, x, y, w, h))
                data = counts(layers, inside, side)
                for r, c in zip(*np.nonzero(data["pixels"]), strict=True):
                    size = side * 10
                    a, b = x + int(c) * size, y - int(r) * size
                    cell = projected.intersection(box(a, b - size, a + size, b))
                    if cell.area <= 0:
                        continue
                    cells.append(
                        dict(
                            type="Feature",
                            geometry=mapping(project(cell, unproject)),
                            properties=dict(
                                pixels=int(data["pixels"][r, c]),
                                **{k: data[k][r, c].tolist() for k in CLASSES},
                            ),
                        )
                    )
    pixels = sum(f["properties"]["pixels"] for f in cells)
    if not pixels:
        raise ValueError("Aucun pixel commun aux dates choisies. Agrandissez ou déplacez la zone.")
    annual = [
        dict(year=year, **{k: sum(f["properties"][k][i] for f in cells) / 100 for k in CLASSES})
        for i, year in enumerate(years)
    ]
    return dict(
        annual=annual,
        source=SOURCE,
        tiles=sources,
        crs=epsg,
        cell_m=side * 10,
        sha256=windows.hashes,
        compared_ha=pixels / 100,
        excluded_ha=(total - pixels) / 100,
        grid=dict(type="FeatureCollection", features=cells),
    )
