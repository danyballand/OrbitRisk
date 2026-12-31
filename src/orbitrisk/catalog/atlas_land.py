"""Sample the 16× overviews of Impact Observatory's annual Sentinel-2 LULC v2.

Each WGS84 cell gets an equal-angle lattice of sample centres. Shares refer to
the centres valid in all requested years, not the full-resolution 10 m pixels.
https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02
"""

import hashlib
import math
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.features import geometry_mask
from rasterio.transform import Affine, from_origin
from rasterio.warp import reproject
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from orbitrisk.detection.cover_change import VALID
from orbitrisk.detection.landcover import SOURCE, YEARS
from orbitrisk.detection.national import BANDS, URL

ROOT = Path("data/cache/atlas/land")
OVERVIEW_M = 160
CLASSES = {"crop": 5, "built": 7, "water": 1}
VALID_LUT = np.isin(np.arange(256), VALID)
Image = NDArray[np.uint8]
Tile = tuple[Image, Affine, int]
Progress = Callable[[str], None]


def _tiles(zone: BaseGeometry) -> list[str]:
    """Intersect the zone with MGRS bands, including Norway and Svalbard exceptions."""
    west, south, east, north = zone.bounds
    result = []
    for k, band in enumerate(BANDS):
        bottom = k * 8 - 80
        top = bottom + 8 if band != "X" else 84
        if bottom >= north or top <= south:
            continue
        edges = dict(enumerate(range(-180, 181, 6), 1))
        if band == "V":
            edges[32] = 3
        if band == "X":
            edges.update({32: 9, 33: 9, 34: 21, 35: 21, 36: 33, 37: 33})
        for col in range(1, 61):
            left, right = edges[col], edges[col + 1]
            if left >= east or right <= west or left >= right:
                continue
            if zone.intersection(box(left, bottom, right, top)).area > 0:
                result.append(f"{col:02d}{band}")
    return result


def _fetch(tile: str, year: int) -> Tile | None:
    from planetary_computer import sign

    url = f"{URL}{tile}_{year}0101-{year + 1}0101.tif"
    try:
        # Open the reduced image directly. Never materialise the native UTM tile.
        with (
            rasterio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_CONNECTTIMEOUT="8",
                GDAL_HTTP_TIMEOUT="25",
                GDAL_HTTP_MAX_RETRY="0",
                CPL_VSIL_CURL_USE_HEAD="NO",
            ),
            rasterio.open(sign(url), OVERVIEW_LEVEL=3) as src,
        ):
            if (
                not all(159 < size < 161 for size in src.res)
                or src.width * src.height > 32_000_000
                or src.dtypes[0] != "uint8"
            ):
                raise ValueError("Aperçu Sentinel-2 incompatible.")
            return src.read(1), src.transform, int(src.crs.to_epsg())
    except rasterio.errors.RasterioIOError as exc:
        if re.search(r"\b404\b", str(exc)):
            return None
        if re.search(r"\b429\b", str(exc)):
            raise HTTPError(url, 429, "Quota satellite atteint.", Message(), BytesIO()) from None
        raise OSError(f"Lecture satellite impossible pour {tile} ({year}).") from None


def _fingerprint(key: str, data: Image, transform: Affine, epsg: int) -> str:
    digest = hashlib.sha256(f"{key}:{data.shape}:{tuple(transform)}:{epsg}".encode())
    digest.update(data.tobytes())
    return digest.hexdigest()


def _overview(tile: str, year: int) -> Tile | None:
    key = f"io-v2-{tile}-{year}-x16"
    path = ROOT / f"{key}.npz"
    if path.exists():
        with np.load(path, allow_pickle=False) as cache:
            data = cache["data"]
            transform = Affine(*cache["affine"].tolist())
            epsg = int(cache["epsg"])
            if (
                data.dtype != np.uint8
                or _fingerprint(key, data, transform, epsg) != cache["sha256"]
            ):
                raise ValueError(f"Aperçu satellite incohérent pour {tile} ({year}).")
            return data, transform, epsg
    result = _fetch(tile, year)
    if result is None:
        return None
    data, transform, epsg = result
    ROOT.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            np.savez_compressed(
                tmp,
                data=data,
                affine=tuple(transform)[:6],
                epsg=epsg,
                sha256=_fingerprint(key, data, transform, epsg),
            )
            tmp.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    return result


def _raster(tiles: list[str], year: int, shape: tuple[int, int], transform: Affine) -> Image:
    image = np.zeros(shape, dtype="uint8")
    for tile in tiles:
        overview = _overview(tile, year)
        if overview is None:
            continue
        data, affine, epsg = overview
        # A cloudy or invalid sample must not erase a valid neighbour at a seam.
        reproject(
            source=np.where(VALID_LUT[data], data, np.uint8(0)),
            destination=image,
            src_crs=f"EPSG:{epsg}",
            src_transform=affine,
            src_nodata=0,
            dst_crs="EPSG:4326",
            dst_transform=transform,
            dst_nodata=0,
            init_dest_nodata=False,
            resampling=rasterio.enums.Resampling.nearest,
        )
    return image


def _shares(images: list[Image], inside: NDArray[np.bool_], side: int) -> dict[str, Any]:
    h, w = inside.shape

    def counts(mask: NDArray[np.bool_]) -> NDArray[np.int64]:
        total: NDArray[np.int64] = mask.reshape(h // side, side, w // side, side).sum(
            axis=(1, 3), dtype=np.int64
        )
        return total

    def percent(a: NDArray[np.int64], b: NDArray[np.int64]) -> NDArray[np.float64]:
        result = np.full(a.shape, np.nan)
        np.divide(a * 100.0, b, out=result, where=b > 0)
        return result

    common = inside.copy()
    for image in images:
        common &= VALID_LUT[image]
    samples = counts(common)
    return dict(
        samples=samples,
        coverage=percent(samples, counts(inside)),
        **{
            key: np.stack([percent(counts(common & (image == code)), samples) for image in images])
            for key, code in CLASSES.items()
        },
    )


def land(
    zone: BaseGeometry,
    west: float,
    north: float,
    step: float,
    width: int,
    height: int,
    years: list[int],
    progress: Progress,
) -> dict[str, Any]:
    """Percentages by year, row (north first), column. Missing measurements are NaN."""
    if not years or len(set(years)) != len(years) or not set(years) <= set(YEARS):
        raise ValueError("Années satellite indisponibles.")
    if (
        zone.is_empty
        or not zone.is_valid
        or zone.area <= 0
        or not all(math.isfinite(x) for x in (west, north, step))
        or min(width, height, step) <= 0
        or width * height > 23_000
        or max(width, height) * step > 6 + step + 1e-10
    ):
        raise ValueError("Grille satellite incompatible.")
    left, bottom, right, top = zone.bounds
    if (
        left < -180
        or right > 180
        or bottom < -80
        or top > 84
        or max(right - left, top - bottom) > 6 + 1e-10
    ):
        raise ValueError("Emprise hors couverture satellite.")
    side = max(1, round(step * 111_320 / OVERVIEW_M))
    if width * height * side**2 > 25_000_000:
        raise ValueError("Emprise satellite trop grande.")
    shape = (height * side, width * side)
    spacing = step / side
    transform = from_origin(west, north, spacing, spacing)
    inside = geometry_mask([zone], out_shape=shape, transform=transform, invert=True)
    if not inside.any():
        raise ValueError("Aucun centre d’échantillon dans la zone.")
    tiles = _tiles(zone)
    progress("Occupation du sol · Sentinel-2")
    images = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(_raster, tiles, y, shape, transform) for y in years]
        try:
            for y, future in zip(years, futures, strict=True):
                progress(f"Occupation du sol · {y}")
                images.append(future.result())
        finally:
            for future in futures:
                future.cancel()
    result = _shares(images, inside, side)
    return dict(
        **result,
        source="Impact Observatory · Sentinel-2 LULC v2 · CC BY 4.0",
        url=SOURCE,
        sample_step_deg=spacing,
        overview_m=OVERVIEW_M,
        tiles=tiles,
    )
