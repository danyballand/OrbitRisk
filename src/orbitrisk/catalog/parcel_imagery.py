"""Sentinel-2 L2A windows for parcel studies, via Earth Search and AWS.

All campaigns use sentinel-2-l2a. Reprocessed COGs can already include the
baseline 04.00 correction even when raster:bands still advertises an offset.
Reuse the world provider's conservative calibration and reject ambiguity.
"""

import json
import math
import re
from datetime import date
from email.message import Message
from functools import lru_cache
from typing import Any
from urllib.error import HTTPError
from urllib.request import urlopen

import numpy as np
import rasterio
from numpy.typing import NDArray
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.windows import Window

from orbitrisk.catalog import world_imagery as sentinel

SIZE = 256
COLLECTION = sentinel.LEGACY
Row = dict[str, Any]


@lru_cache(maxsize=12)
def _projection(epsg: int) -> Transformer:
    return Transformer.from_crs(4326, epsg, always_xy=True)


def _grid(item: Row, lon: float, lat: float) -> Affine:
    epsg = item["properties"]["proj:epsg"]
    if type(epsg) is not int or not (32601 <= epsg <= 32660 or 32701 <= epsg <= 32760):
        raise ValueError("Projection Sentinel-2 hors UTM.")
    projection = _projection(epsg)
    x, y = projection.transform(lon, lat)
    left = round(x / 20) * 20 - 5 * SIZE
    top = round(y / 20) * 20 + 5 * SIZE
    transform = Affine(10, 0, left, 0, -10, top)
    west, south, east, north = projection.transform_bounds(
        left, top - SIZE * 10, left + SIZE * 10, top, direction="INVERSE"
    )
    w, s, e, n = item["bbox"]
    if not (w <= west <= east <= e and s <= south <= north <= n):
        raise ValueError("Emprise incomplète sur cette tuile Sentinel-2.")
    return transform


def _bands(season: bool) -> tuple[str, ...]:
    return ("red", "nir", "scl", "swir16") if season else ("red", "nir", "scl")


def _check(item: Row, *, season: bool = False) -> date:
    props = item["properties"]
    when = date.fromisoformat(props["datetime"][:10])
    if (
        item["collection"] != COLLECTION
        or not re.fullmatch(r"[A-Za-z0-9_]+", item["id"])
        or not ((3 <= when.month <= 8 if season else when.month == 5) and 2018 <= when.year <= 2025)
        or not 0 <= props["eo:cloud_cover"] <= 100
        or not math.isfinite(float(props["s2:processing_baseline"]))
    ):
        raise ValueError("Scène Sentinel-2 incompatible.")
    for key in _bands(season):
        if not item["assets"][key]["href"].startswith(sentinel.HOSTS[COLLECTION]):
            raise ValueError("Source Sentinel-2 inattendue.")
        if key != "scl":
            scale, offset = sentinel._calibration(item, key)
            if not (math.isfinite(scale) and scale > 0 and math.isfinite(offset)):
                raise ValueError("Étalonnage Sentinel-2 invalide.")
    return when


def _page(
    lon: float, lat: float, year: int, first: str, last: str, *, wide: bool = False
) -> list[Row]:
    url = (
        f"{sentinel.STAC}/search?collections={COLLECTION}&limit={500 if wide else 200}"
        f"&bbox={max(-180, lon - 1e-6)},{lat - 1e-6},{min(180, lon + 1e-6)},{lat + 1e-6}"
        f"&datetime={year}-{first}T00:00:00Z/{year}-{last}T23:59:59.999Z"
    )
    with urlopen(url, timeout=25) as response:
        limit = 16_000_000 if wide else 8_000_000
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise OSError("Réponse Earth Search trop volumineuse.")
    try:
        page = json.loads(raw)
        items = page["features"]
        # Earth Search includes a next link even when all matched items were returned.
        if not isinstance(items, list) or page.get("numberMatched", len(items)) != len(items):
            raise OSError("Réponse Earth Search incomplète.")
    except (ValueError, KeyError, TypeError) as exc:
        raise OSError("Réponse Earth Search illisible.") from exc

    return items


def candidates(lon: float, lat: float, year: int, *, season: bool = False) -> list[dict[str, Any]]:
    """Rank individual STAC items. Multiple revisions can share an acquisition date."""
    if not (-180 <= lon <= 180 and -80 <= lat <= 84 and type(year) is int and 2018 <= year <= 2025):
        raise ValueError("Point ou année Sentinel-2 hors limites.")
    if season:
        try:
            items = _page(lon, lat, year, "03-01", "08-31", wide=True)
        except OSError as exc:
            # A large STAC response can exceed an upstream gateway limit.
            # Retry smaller date ranges, never a partial page or a quota failure.
            if isinstance(exc, HTTPError) and exc.code not in (413, 502, 503, 504):
                raise
            items = []
            for first, last in (("03-01", "04-30"), ("05-01", "06-30"), ("07-01", "08-31")):
                items.extend(_page(lon, lat, year, first, last))
    else:
        items = _page(lon, lat, year, "05-01", "05-31")

    ranked = []
    for item in items:
        try:
            when = _check(item, season=season)
            if when.year != year:
                continue
            _grid(item, lon, lat)
            key = (item["properties"]["eo:cloud_cover"], abs(when.day - 15), item["id"])
            ranked.append((key, item))
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
            continue
    ranked.sort(key=lambda pair: pair[0])
    return [item for _, item in ranked]


def _band(url: str, epsg: int, transform: Affine, resolution: int) -> NDArray[Any]:
    side = SIZE * 10 // resolution
    with rasterio.open(url) as src:
        row, col = src.index(transform.c, transform.f)
        window = Window(col, row, side, side)
        if (
            src.crs is None
            or src.crs.to_epsg() != epsg
            or src.window_transform(window)
            != Affine(resolution, 0, transform.c, 0, -resolution, transform.f)
            or min(row, col) < 0
            or row + side > src.height
            or col + side > src.width
        ):
            raise ValueError("Grille Sentinel-2 incompatible.")
        values: NDArray[Any] = src.read(
            1, window=window, out_shape=(SIZE, SIZE), resampling=Resampling.nearest
        )
        return values


def read(item: dict[str, Any], lon: float, lat: float, *, season: bool = False) -> dict[str, Any]:
    """Fetch aligned COG windows. Leave cloud and coverage policy to the caller."""
    when = _check(item, season=season)
    transform = _grid(item, lon, lat)
    props = item["properties"]
    epsg = props["proj:epsg"]
    urls = {key: item["assets"][key]["href"] for key in _bands(season)}
    url = f"{sentinel.STAC}/collections/{COLLECTION}/items/{item['id']}"
    bands: dict[str, NDArray[Any]] = {}
    calibration = {}
    try:
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_TIMEOUT="20",
            GDAL_HTTP_CONNECTTIMEOUT="6",
            GDAL_HTTP_MAX_RETRY="0",
            CPL_VSIL_CURL_USE_HEAD="NO",
        ):
            for key, href in urls.items():
                raw = _band(href, epsg, transform, 20 if key in ("scl", "swir16") else 10)
                if key == "scl":
                    bands[key] = raw.astype(np.uint8, copy=False)
                else:
                    scale, offset = sentinel._calibration(item, key)
                    calibration[key] = dict(scale=scale, offset=offset)
                    values = raw.astype(np.float64)
                    values[raw == 0] = np.nan
                    bands[key] = values * scale + offset
    except rasterio.errors.RasterioIOError as exc:
        if re.search(r"\b429\b", str(exc)):
            raise HTTPError(url, 429, "Quota Sentinel-2 atteint.", Message(), None) from exc
        raise
    source = dict(
        collection=COLLECTION,
        url=url,
        urls=urls,
        cloud_cover=props["eo:cloud_cover"],
        processing_baseline=props["s2:processing_baseline"],
        boa_offset_applied=props.get("earthsearch:boa_offset_applied"),
        calibration=calibration,
        scl_resampling="nearest",
    )
    return dict(
        id=item["id"], date=when.isoformat(), crs=epsg, transform=transform, source=source, **bands
    )
