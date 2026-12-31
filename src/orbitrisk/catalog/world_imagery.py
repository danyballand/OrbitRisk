"""Dated Copernicus Sentinel-2 L2A, requested month only, via Element 84 Earth Search.

Radiometry and the legacy COG offset caveat:
https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md
https://github.com/Element84/earth-search/issues/9
https://github.com/Element84/earth-search/issues/71

SCL classes 4–6 (vegetation, bare surfaces, water), NDVI (B08/B04), NDMI (B08/B11):
https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/scene-classification/
https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/ndvi/
https://custom-scripts.sentinel-hub.com/sentinel-2/ndmi/
"""

import base64
import calendar
import hashlib
import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError
from urllib.request import urlopen

import numpy as np
import rasterio
from numpy.typing import NDArray
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.windows import Window

ROOT = Path("data/cache/world/satellite")
STAC = "https://earth-search.aws.element84.com/v1"
C1 = "sentinel-2-c1-l2a"
LEGACY = "sentinel-2-l2a"
HOSTS = {
    C1: "https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a/",
    LEGACY: "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/",
}
BANDS = ("red", "green", "blue", "nir", "swir16")
SIZE = 64
MIN_VALID = 0.70
Row = dict[str, Any]
Layer = NDArray[np.float64]


def _calibration(item: Row, key: str) -> tuple[float, float]:
    meta = item["assets"][key]["raster:bands"][0]
    props = item["properties"]
    # Collection 1 stores unadjusted DN, even on reprocessed pre-2022 acquisitions.
    # Legacy COGs can still advertise -0.1 after the provider removed the offset.
    if item["collection"] == C1:
        offset = float(meta["offset"])
    elif (
        props.get("earthsearch:boa_offset_applied") is True
        or float(props["s2:processing_baseline"]) < 4
    ):
        offset = 0.0
    else:
        # Ambiguous legacy metadata (Element 84 #71). Never guess from the year.
        raise ValueError("Étalonnage Sentinel-2 ambigu.")
    return float(meta["scale"]), offset


def _search(lat: float, lon: float, month: str, last: int) -> list[Row]:
    url = (
        f"{STAC}/search?collections={C1},{LEGACY}&limit=80"
        f"&bbox={max(-180, lon - 1e-6)},{lat - 1e-6},{min(180, lon + 1e-6)},{lat + 1e-6}"
        f"&datetime={month}-01T00:00:00Z/{month}-{last}T23:59:59.999Z"
    )
    with urlopen(url, timeout=20) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise OSError("Réponse Earth Search trop volumineuse.")
    try:
        rows = json.loads(raw)["features"]
    except (ValueError, KeyError, TypeError) as exc:
        raise OSError("Réponse Earth Search illisible.") from exc
    choices: dict[str, Row] = {}
    for row in sorted(rows, key=lambda x: x["collection"] != C1):
        prefix = HOSTS.get(row["collection"])
        day = row["properties"]["datetime"][:10]
        if not (
            prefix and day.startswith(month + "-") and re.fullmatch(r"[A-Za-z0-9_]+", row["id"])
        ):
            continue
        assets = row["assets"]
        if not all(assets.get(k, {}).get("href", "").startswith(prefix) for k in (*BANDS, "scl")):
            continue
        try:
            for key in BANDS:
                _calibration(row, key)
        except (ValueError, KeyError, TypeError):
            continue
        # Overlapping UTM tiles and duplicate processing baselines can share a day.
        if (
            day not in choices
            or row["properties"]["eo:cloud_cover"] < choices[day]["properties"]["eo:cloud_cover"]
        ):
            choices[day] = row
    return sorted(choices.values(), key=lambda x: (x["properties"]["eo:cloud_cover"], x["id"]))[:5]


def _read(item: Row, key: str, x: int, y: int) -> Layer:
    asset = item["assets"][key]
    resolution = 20 if key in ("scl", "swir16") else 10
    side = SIZE * 20 // resolution
    with (
        rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_TIMEOUT="15",
            GDAL_HTTP_CONNECTTIMEOUT="6",
            GDAL_HTTP_MAX_RETRY="0",
            CPL_VSIL_CURL_USE_HEAD="NO",
        ),
        rasterio.open(asset["href"]) as src,
    ):
        if (
            src.res != (resolution, resolution)
            or src.crs.to_epsg() != item["properties"]["proj:epsg"]
        ):
            raise ValueError("Grille Sentinel-2 incompatible.")
        row, col = src.index(x, y)
        if src.xy(row, col, offset="ul") != (x, y):
            raise ValueError("Bandes Sentinel-2 désalignées.")
        window = Window(col - side // 2, row - side // 2, side, side)
        raw: Layer = src.read(1, window=window, boundless=True, fill_value=0).astype("float64")
    if key == "scl":
        return raw
    scale, offset = _calibration(item, key)
    raw[raw == 0] = np.nan
    return raw * scale + offset


def _png(rgb: list[Layer], valid: NDArray[np.bool_]) -> bytes:
    # Fixed 0–0.30 surface reflectance stretch across dates. No synthetic infill.
    rgba = np.zeros((4, SIZE * 2, SIZE * 2), dtype="uint8")
    rgba[:3] = np.clip(np.nan_to_num(np.stack(rgb)) * (255 / 0.30), 0, 255)
    rgba[3] = valid.repeat(2, 0).repeat(2, 1) * 255
    with MemoryFile() as mem:
        with mem.open(driver="PNG", width=SIZE * 2, height=SIZE * 2, count=4, dtype="uint8") as dst:
            dst.write(rgba)
        return bytes(mem.read())


def _measure(valid: NDArray[np.bool_], bands: list[Layer]) -> Row | None:
    def mean20(a: Layer) -> Layer:
        mean: Layer = a.reshape(SIZE, 2, SIZE, 2).mean(axis=(1, 3))
        return mean

    red, green, blue, nir = map(mean20, bands[:4])
    swir = bands[4]
    for a in (red, green, blue, nir, swir):
        valid = valid & np.isfinite(a) & (a >= 0)
    valid &= (nir + red > 0) & (nir + swir > 0)
    coverage = float(valid.mean())
    if coverage < MIN_VALID:
        return None

    def index(other: Layer) -> float:
        a, b = nir[valid], other[valid]
        return float(np.mean((a - b) / (a + b)))

    png = _png(bands[:3], valid)
    return dict(
        ndvi=index(red),
        ndmi=index(swir),
        coverage=coverage,
        image=base64.b64encode(png).decode("ascii"),
        sha256=hashlib.sha256(png).hexdigest(),
    )


def _encode(data: Row) -> bytes:
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def _cache(path: Path, data: Row) -> None:
    checksum = hashlib.sha256(path.stem.encode() + _encode(data)).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(_encode(dict(scene=data, checksum=checksum)))
            tmp.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def scene(lat: float, lon: float, year: int, month: int, progress: Callable[[str], None]) -> Row:
    """Return one 1,280 m square. Coverage is a fraction. sha256 identifies the RGBA PNG."""
    if not (-80 <= lat <= 84 and -180 <= lon <= 180 and 2018 <= year <= 2025 and 1 <= month <= 12):
        raise ValueError("Coordonnées ou période Sentinel-2 hors limites.")
    period = f"{year:04d}-{month:02d}"
    key = hashlib.sha256(
        _encode(dict(v=1, lat=float(lat), lon=float(lon), period=period))
    ).hexdigest()
    path = ROOT / f"{key}.json"
    progress(f"Sentinel-2 · {period}")
    missing = f"Aucune scène Sentinel-2 exploitable en {period}."
    if path.exists():
        try:
            cached = json.loads(path.read_bytes())
            data: Row = cached["scene"]
            if hashlib.sha256(key.encode() + _encode(data)).hexdigest() != cached["checksum"]:
                raise ValueError("checksum")
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("Cache Sentinel-2 incohérent.") from exc
        if not data:
            raise ValueError(missing)
        return data
    candidates = _search(lat, lon, period, calendar.monthrange(year, month)[1])
    for item in candidates:
        props = item["properties"]
        day = props["datetime"][:10]
        progress(f"Sentinel-2 · contrôle du {day}")
        epsg = props["proj:epsg"]
        east, north = Transformer.from_crs(4326, epsg, always_xy=True).transform(lon, lat)
        x, y = round(east / 20) * 20, round(north / 20) * 20
        try:
            valid = np.isin(_read(item, "scl", x, y), [4, 5, 6])
            if valid.mean() < MIN_VALID:
                continue
            progress(f"Sentinel-2 · cinq bandes du {day}")
            with ThreadPoolExecutor(max_workers=5) as pool:
                futures = [pool.submit(_read, item, k, x, y) for k in BANDS]
                result = _measure(valid, [f.result() for f in futures])
        except rasterio.errors.RasterioIOError as exc:
            if re.search(r"\b429\b", str(exc)):
                raise HTTPError(STAC, 429, "Quota Sentinel-2 atteint.", Message(), None) from exc
            raise
        if result is None:
            continue
        result.update(
            date=day,
            item=item["id"],
            url=f"{STAC}/collections/{item['collection']}/items/{item['id']}",
            epsg=epsg,
            x=x,
            y=y,
            width_m=SIZE * 20,
            resolution_m=20,
        )
        _cache(path, result)
        return result
    # Remember inspected cloud gaps. Never turn acquisition errors into permanent gaps.
    if candidates:
        _cache(path, {})
    raise ValueError(missing)
