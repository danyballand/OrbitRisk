"""Static relief from Copernicus GLO-90 surface elevations and Water Body Mask.

The AWS COGs retain north and west point samples, dropping duplicated south
and east samples. Their longitudinal spacing varies by latitude.
https://copernicus-dem-30m.s3.amazonaws.com/readme.html
Copernicus DEM Product Handbook, table 8 (WBM 0 = land, 1/2/3 = ocean/lake/river).
"""

import hashlib
import math
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Any
from urllib.request import urlopen

import numpy as np
import shapely
from numpy.typing import NDArray
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

ROOT = Path("data/cache/atlas/terrain")
BUCKET = "https://copernicus-dem-90m.s3.amazonaws.com/"
URL = "https://registry.opendata.aws/copernicus-dem/"
ATTRIBUTION = (
    "produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence "
    "and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; "
    "all rights reserved"
)
CACHE_LIMIT = 480_000_000
LOCK = Lock()
GRID = 30
HEIGHT = 1200
MIN_SLOPE = 2
HALF_ANGLE = 60
Floats = NDArray[np.float64]


def _file(key: str) -> bytes:
    """Keep immutable source files with a checksum. Never evict user data."""
    name = Path(key).name
    cached = next(ROOT.glob(f"{name}-*"), None)
    if cached:
        raw = cached.read_bytes()
        if cached.name != name + "-" + hashlib.sha256(raw).hexdigest():
            raise ValueError(f"Cache relief incohérent pour {name}.")
        return raw
    with urlopen(BUCKET + key, timeout=25) as response:
        raw = bytes(response.read(10_000_001))
    if not raw or len(raw) > 10_000_000:
        raise ValueError("Taille de la source relief inattendue.")
    with LOCK:
        ROOT.mkdir(parents=True, exist_ok=True)
        if sum(f.stat().st_size for f in ROOT.iterdir()) + len(raw) <= CACHE_LIMIT:
            path = ROOT / (name + "-" + hashlib.sha256(raw).hexdigest())
            with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
                temp = Path(tmp.name)
                try:
                    tmp.write(raw)
                    tmp.close()
                    temp.replace(path)
                finally:
                    temp.unlink(missing_ok=True)
    return raw


def _prefix(x: int, y: int) -> str:
    lat = f"{'N' if y >= 0 else 'S'}{abs(y):02d}_00"
    lon = f"{'E' if x >= 0 else 'W'}{abs(x):03d}_00"
    return f"Copernicus_DSM_COG_30_{lat}_{lon}"


def _width(y: int) -> int:
    centre = abs(y + 0.5)
    return next(
        n
        for upper, n in ((50, 1200), (60, 800), (70, 600), (80, 400), (85, 240), (90, 120))
        if centre < upper
    )


def _surface(x: int, y: int, requests: list[dict[str, str]] | None = None) -> Floats:
    prefix = _prefix(x, y)
    folder = f"{prefix}_DEM/"
    width = _width(y)
    grid = from_origin(x - 0.5 / width, y + 1 + 0.5 / HEIGHT, 1 / width, 1 / HEIGHT)

    def read(key: str) -> Floats:
        raw = _file(folder + key)
        if requests is not None:
            requests.append(dict(url=BUCKET + folder + key, sha256=hashlib.sha256(raw).hexdigest()))
        with MemoryFile(raw) as mem, mem.open() as src:
            if (
                src.crs.to_epsg() != 4326
                or (src.height, src.width) != (HEIGHT, width)
                or not src.transform.almost_equals(grid, precision=1e-10)
            ):
                raise ValueError("Grille Copernicus GLO-90 inattendue.")
            values: Floats = src.read(1, masked=True).astype(np.float64).filled(np.nan)
            return values

    data = read(f"{prefix}_DEM.tif")
    water = read(f"AUXFILES/{prefix}_WBM.tif")
    # Keep coastal land at or below sea level. The WBM provides the water flag.
    data[(water != 0) | ~np.isfinite(data)] = np.nan
    return data


def _spacing(lat: Floats, width: int) -> tuple[Floats, Floats]:
    """Length of a native grid step on the WGS84 reference ellipsoid, in metres."""
    angle = np.deg2rad(lat)
    e2 = 0.0066943799901413165
    f = 1 - e2 * np.sin(angle) ** 2
    degree = 6378137.0 * math.pi / 180
    dx: Floats = degree * np.cos(angle) / np.sqrt(f) / width
    dy: Floats = degree * (1 - e2) / (f**1.5) / HEIGHT
    return dx, dy


def _gradients(z: Floats, lat: Floats) -> tuple[Floats, NDArray[np.bool_]]:
    """Horn 3×3 derivatives. A rise to the north means a south-facing slope."""
    dx, dy = _spacing(lat[1:-1, None], z.shape[1])
    east = (
        z[:-2, 2:] + 2 * z[1:-1, 2:] + z[2:, 2:] - z[:-2, :-2] - 2 * z[1:-1, :-2] - z[2:, :-2]
    ) / (8 * dx)
    north = (
        z[:-2, :-2] + 2 * z[:-2, 1:-1] + z[:-2, 2:] - z[2:, :-2] - 2 * z[2:, 1:-1] - z[2:, 2:]
    ) / (8 * dy)
    grade = np.hypot(east, north)
    slope = np.full_like(z, np.nan)
    slope[1:-1, 1:-1] = np.degrees(np.arctan(grade))
    slope[~np.isfinite(z)] = np.nan
    facing = np.zeros(z.shape, dtype=bool)
    # Project the downhill direction onto the equatorward axis without aspect wrap.
    facing[1:-1, 1:-1] = (slope[1:-1, 1:-1] >= MIN_SLOPE - 1e-10) & (
        north * np.sign(lat[1:-1, None]) >= grade * (math.cos(math.radians(HALF_ANGLE)) - 1e-12)
    )
    return slope, facing


def _aggregate(zone: BaseGeometry, x: int, y: int, z: Floats) -> dict[str, Any]:
    h, w = z.shape
    lat = y + 1 - np.arange(h) / h
    lon = x + np.arange(w) / w
    inside = shapely.contains_xy(zone, lon[None, :], lat[:, None])
    slope, facing = _gradients(z, lat)
    valid = inside & np.isfinite(slope)
    cells = (np.arange(h) * GRID // h)[:, None] * GRID + (np.arange(w) * GRID // w)[None, :]
    index = cells[valid]
    count = np.bincount(index, minlength=GRID * GRID)
    total = np.bincount(cells[inside], minlength=GRID * GRID)

    def ratio(a: NDArray[Any], b: NDArray[np.int64]) -> Floats:
        out = np.full(a.shape, np.nan)
        np.divide(a, b, out=out, where=b > 0)
        return out.reshape(GRID, GRID)

    def mean(values: Floats | NDArray[np.bool_]) -> Floats:
        return ratio(np.bincount(index, weights=values[valid], minlength=GRID * GRID), count)

    return dict(
        elevation=mean(z),
        slope=mean(slope),
        exposure=100 * mean(facing),
        coverage=ratio(100.0 * count, total),
        samples=count.reshape(GRID, GRID),
    )


def terrain(
    zone: BaseGeometry,
    west: float,
    north: float,
    step: float,
    width: int,
    height: int,
    progress: Callable[[str], None],
) -> dict[str, Any]:
    """Native-centre means in north-first 1/30° cells. All three metrics use one mask."""
    if (
        not math.isclose(step, 1 / GRID)
        or not (1 <= width <= 181 and 1 <= height <= 181)
        or width * height > 23000
        or not (-180 <= west <= 180 and -90 <= north <= 90)
        or zone.is_empty
        or not zone.is_valid
        or zone.area <= 0
    ):
        raise ValueError("Emprise ou pas de grille relief incompatible.")
    left, top = round(west * GRID), round(north * GRID)
    if (
        abs(left - west * GRID) > 1e-8
        or abs(top - north * GRID) > 1e-8
        or left + width > 180 * GRID
        or top - height < -90 * GRID
    ):
        raise ValueError("Grille relief décalée.")
    progress("Relief · catalogue Copernicus GLO-90")
    inventory = set(_file("tileList.txt").decode("ascii").splitlines())
    if not inventory:
        raise ValueError("Inventaire du relief absent.")
    tiles = [
        (x, y)
        for y in range((top - height) // GRID, (top - 1) // GRID + 1)
        for x in range(left // GRID, (left + width - 1) // GRID + 1)
        if zone.intersection(box(x, y, x + 1, y + 1)).area > 0
    ]
    shapely.prepare(zone)
    shape = (height, width)
    layers = {k: np.full(shape, np.nan) for k in ("elevation", "slope", "exposure", "coverage")}
    layers["samples"] = np.zeros(shape, dtype=np.int64)
    used = []
    # Bounded batches avoid retaining a full regional DEM or launching all requests at once.
    for offset in range(0, len(tiles), 4):
        batch = tiles[offset : offset + 4]
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {
                (x, y): pool.submit(_surface, x, y)
                for x, y in batch
                if _prefix(x, y) + "_DEM" in inventory
            }
            for i, (x, y) in enumerate(batch):
                progress(f"Relief · tuile {offset + i + 1}/{len(tiles)}")
                if (x, y) in jobs:
                    z = jobs[x, y].result()
                    used.append(_prefix(x, y))
                else:
                    # Pure ocean tiles are absent from the source inventory.
                    z = np.full((HEIGHT, _width(y)), np.nan)
                values = _aggregate(zone, x, y, z)
                r, c = top - (y + 1) * GRID, x * GRID - left
                r0, r1 = max(0, r), min(height, r + GRID)
                c0, c1 = max(0, c), min(width, c + GRID)
                for name, layer in layers.items():
                    layer[r0:r1, c0:c1] = values[name][r0 - r : r1 - r, c0 - c : c1 - c]
    return dict(
        **layers,
        source="Copernicus DEM GLO-90 · DSM 2021 · AWS",
        url=URL,
        attribution=ATTRIBUTION,
        tiles=used,
        resolution_m=90,
        vertical_datum="EGM2008",
        elevation_unit="m",
        slope_unit="°",
        exposure_unit="%",
        exposure_min_slope_deg=MIN_SLOPE,
        exposure_half_angle_deg=HALF_ANGLE,
        method="Horn 3×3 · WGS84 · WBM = 0 · voisinage terrestre complet",
        exposure_definition=(
            "Part des centres valides orientés vers l’équateur ±60° sur une pente ≥ 2°, "
            "plats compris dans le dénominateur."
        ),
    )
