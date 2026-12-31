"""Read monthly TerraClimate v1.1 subsets from the provider's THREDDS server.

The global NCSS axes place centres 1/7200° west and south of the nominal
1/30° grid. Use native pixel indices, validate the axes of every response
and preserve this offset in the returned metadata. Do not mix in v1.0.
https://www.climatologylab.org/terraclimate.html
"""

import gzip
import hashlib
import io
import math
import time
import zlib
from collections.abc import Callable
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
from numpy.typing import NDArray
from scipy.io import netcdf_file

ROOT = Path("data/cache/atlas/weather")
BASE = "https://thredds.northwestknowledge.net/thredds/ncss/grid/"
DOI = "10.5281/zenodo.23961197"
OFFSET = -1 / 7200
# Native northern and southern outer edges in nominal grid steps.
TOP, BOTTOM = 2446, -1697
MAX_VALUES = 4_000_000  # at most 16 MB of int32 cells per request
MAX_BYTES = 16_250_000
Progress = Callable[[str], None]


def _url(var: str, x: int, y: int, w: int, h: int, start: int, end: int) -> str:
    # NCSS rounds each bound to its nearest centre. Give single rows/columns
    # a small positive span because the service rejects zero-area boxes.
    params = dict(
        var=var,
        north=f"{(y - 0.5) / 30 + (0.005 if h == 1 else 0):.8f}",
        south=f"{(y - h + 0.5) / 30 - (0.005 if h == 1 else 0):.8f}",
        west=f"{(x + 0.5) / 30 - (0.005 if w == 1 else 0):.8f}",
        east=f"{(x + w - 0.5) / 30 + (0.005 if w == 1 else 0):.8f}",
        time_start=f"{start}-01-01T00:00:00Z",
        time_end=f"{end}-12-01T00:00:00Z",
        accept="netcdf",
    )
    return f"{BASE}agg_terraclimate_{var}_1950_CurrentYear_GLOBE.nc?" + urlencode(params)


def _download(url: str, progress: Progress) -> bytes:
    time.sleep(0.5)
    with urlopen(url, timeout=90) as response:
        buffer = io.BytesIO()
        while chunk := response.read(1_000_000):
            buffer.write(chunk)
            if buffer.tell() > MAX_BYTES:
                raise ValueError("Réponse TerraClimate trop volumineuse.")
            progress(f"TerraClimate · {buffer.tell() / 1e6:.1f} Mo reçus")
    return buffer.getvalue()


def _decode(
    raw: bytes, var: str, x: int, y: int, w: int, h: int, start: int, end: int
) -> NDArray[np.float32]:
    days = [
        (date(year, month, 1) - date(1900, 1, 1)).days
        for year in range(start, end + 1)
        for month in range(1, 13)
    ]
    with netcdf_file(io.BytesIO(raw), mmap=False) as ds:
        axes = ds.variables
        if ds.version != b"v1.1" or ds.id != DOI.encode():
            raise ValueError("Version TerraClimate inattendue.")
        if axes["time"].units != b"days since 1900-01-01 00:00:00" or not np.array_equal(
            axes["time"].data, days
        ):
            raise ValueError("Calendrier mensuel TerraClimate incomplet ou décalé.")
        for key, expected in (
            ("lat", (y - np.arange(h) - 0.5) / 30 + OFFSET),
            ("lon", (x + np.arange(w) + 0.5) / 30 + OFFSET),
        ):
            actual = axes[key].data
            if actual.shape != expected.shape or not np.allclose(
                actual, expected, rtol=0, atol=1e-7
            ):
                raise ValueError("Grille TerraClimate décalée.")
        band = axes[var]
        if (
            band.dimensions != ("time", "lat", "lon")
            or band.shape != (len(days), h, w)
            or band.units != {"tmin": b"degC", "tmax": b"degC", "srad": b"W/m^2"}.get(var, b"mm")
            or not math.isfinite(band.add_offset)
            or not 0 < band.scale_factor <= 1
        ):
            raise ValueError(f"Format TerraClimate invalide pour {var}.")
        # Mask packed integers before applying the source's CF scale and offset.
        values = band.data.astype(np.float64)
        values[band.data == band._FillValue] = np.nan
        values *= band.scale_factor
        values += band.add_offset
        if var == "srad":
            values[(values < 0) | (values > 1400)] = np.nan
        return np.asarray(values, dtype=np.float32)


def _layer(
    var: str, x: int, y: int, w: int, h: int, start: int, end: int, progress: Progress
) -> tuple[NDArray[np.float32], dict[str, Any]]:
    url = _url(var, x, y, w, h, start, end)
    key = hashlib.sha256(url.encode()).hexdigest()
    cached = next(ROOT.glob(f"{key}-*.nc.gz"), None)
    progress(f"TerraClimate · {var} · {start}–{end}")
    if cached:
        try:
            with gzip.open(cached) as source:
                raw = source.read(MAX_BYTES + 1)
        except (OSError, EOFError, zlib.error) as exc:
            raise ValueError("Cache TerraClimate illisible.") from exc
    else:
        raw = _download(url, progress)
    digest = hashlib.sha256(raw).hexdigest()
    path = ROOT / f"{key}-{digest}.nc.gz"
    if cached and (cached != path or len(raw) > MAX_BYTES):
        raise ValueError("Empreinte du cache TerraClimate incorrecte.")
    try:
        data = _decode(raw, var, x, y, w, h, start, end)
    except (AttributeError, KeyError, TypeError, IndexError) as exc:
        raise ValueError(f"Réponse TerraClimate invalide pour {var}.") from exc
    if not cached:
        ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            tmp.write(gzip.compress(raw, compresslevel=1, mtime=0))
        Path(tmp.name).replace(path)
    return data, dict(variable=var, start=start, end=end, url=url, sha256=digest, bytes=len(raw))


def grid(
    west: float,
    north: float,
    width: int,
    height: int,
    start: int,
    end: int,
    progress: Progress,
) -> dict[str, Any]:
    """Return monthly (time, north-to-south, west-to-east) arrays and provenance.

    West and north are nominal outer edges. temp is the midpoint of monthly
    mean daily lows and highs, in °C. rain and deficit are monthly mm totals.
    Unobserved cells, including latitudes outside the product, remain NaN.
    """
    variables = (("ppt", "rain"), ("def", "deficit"), ("tmin", "temp"), ("tmax", "temp"))
    return _read(west, north, width, height, start, end, progress, variables)


def solar(
    west: float,
    north: float,
    width: int,
    height: int,
    start: int,
    end: int,
    progress: Progress,
) -> dict[str, Any]:
    """Read monthly mean incident shortwave flux (W/m²) independently of the climate grid."""
    return _read(west, north, width, height, start, end, progress, (("srad", "solar"),))


def _read(
    west: float,
    north: float,
    width: int,
    height: int,
    start: int,
    end: int,
    progress: Progress,
    variables: tuple[tuple[str, str], ...],
) -> dict[str, Any]:
    if not (-180 <= west <= 180 and -90 <= north <= 90):
        raise ValueError("Coordonnées TerraClimate invalides.")
    x, y = round(west * 30), round(north * 30)
    if (
        any(type(i) is not int for i in (start, end, width, height))
        or not 1950 <= start <= end <= 2025
        or end - start + 1 > 46
        or not (1 <= width <= 181 and 1 <= height <= 181 and width * height <= 23_000)
        or x + width > 5400
        or y - height < -2700
        or abs(x - west * 30) > 1e-6
        or abs(y - north * 30) > 1e-6
    ):
        raise ValueError("Emprise, alignement ou période TerraClimate invalide.")
    shape = (12 * (end - start + 1), height, width)
    result: dict[str, Any] = dict(
        source="TerraClimate v1.1 · Abatzoglou et al. · CC BY 4.0",
        url=f"https://doi.org/{DOI}",
        center_offset_degrees=dict(lat=OFFSET, lon=OFFSET),
        requests=[],
        **{key: np.full(shape, np.nan, dtype=np.float32) for key in {key for _, key in variables}},
    )
    top = min(y, TOP)
    rows = top - max(y - height, BOTTOM)
    if rows <= 0:
        return result
    years = MAX_VALUES // (12 * rows * width)
    for first in range(start, end + 1, years):
        last = min(first + years - 1, end)
        months = slice((first - start) * 12, (last - start + 1) * 12)
        for var, key in variables:
            layer, info = _layer(var, x, top, width, rows, first, last, progress)
            result["requests"].append(info)
            target = result[key][months, y - top : y - top + rows]
            if var == "tmax":
                target += layer
                target *= 0.5
            else:
                target[:] = layer
    return result
