"""Aggregate unfilled SAGE crop calendars and harvested area to the 0.5° climate grid."""

import gzip
import hashlib
import shutil
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryFile
from typing import Any
from urllib.request import urlopen

import numpy as np
from numpy.typing import NDArray
from scipy.io import netcdf_file

Data = dict[str, Any]
Months = NDArray[np.uint8]
Areas = NDArray[np.float64]
Maps = dict[str, tuple[Months, Months]]
BASE = "https://sage-public-files.s3.amazonaws.com/crop-calendar-dataset/"
SUFFIX = ".crop.calendar.nc.gz"
FILES = {
    "Wheat": "94551683cd026f6e183afbb13341cffcdcc6c021fe720fba8b66fdee6b49d8b1",
    "Wheat.Winter": "b969eeac52c6b1f0f78e59280bdc5e82ee14412bc1ff80fa6e836c889742eec5",
    "Maize": "3116ac4ed050f05f88b09cc31212f508e0b335813dbd041beb38cce52efe5a50",
    "Rice": "449de15d8b6be496c72db29731997d0456efc3765d6f5519231d9ede7eb3e314",
    "Soybeans": "8e0cfcc20361e1d1826105ae81d6f77ba3aa9cac7204f0289012aada5afb5249",
    "Potatoes": "82f72c668f101e12a184a8e73d89e0d6864072d990c2700c230a642ef96cfce5",
}
CROPS = {
    "wheat": "Wheat",
    "maize": "Maize",
    "rice": "Rice",
    "soy": "Soybeans",
    "potato": "Potatoes",
}
MONTH_ENDS = np.array([31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365])
SHAPE = (2160, 4320)


def _url(name: str) -> str:
    return BASE + "netcdf5min/" + name + SUFFIX


def _source(directory: Path, name: str) -> Path:
    path = directory / (name + SUFFIX)
    if path.exists():
        raw = path.read_bytes()
    else:
        with urlopen(_url(name), timeout=120) as stream:
            raw = stream.read(10_000_000)
    if hashlib.sha256(raw).hexdigest() != FILES[name]:
        raise ValueError(f"Archive SAGE incompatible pour {name}.")
    if not path.exists():
        with NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(raw)
        Path(tmp.name).replace(path)
    return path


def _read(path: Path) -> tuple[Months, Months, Areas]:
    # Only compressed archives pinned by SHA-256 are opened. Map one native grid at a time.
    with TemporaryFile(dir=path.parent) as tmp:
        with gzip.open(path) as src:
            shutil.copyfileobj(src, tmp, length=1 << 20)
        tmp.seek(0)
        with netcdf_file(tmp, mmap=True) as f:
            return _native(f)


def _native(ds: netcdf_file) -> tuple[Months, Months, Areas]:
    for key, expected in (
        ("latitude", 90 - (np.arange(SHAPE[0]) + 0.5) / 12),
        ("longitude", (np.arange(SHAPE[1]) + 0.5) / 12 - 180),
    ):
        if ds.variables[key].shape != expected.shape or not np.allclose(
            ds.variables[key][:], expected, atol=0.00003, rtol=0
        ):
            raise ValueError("Grille SAGE incompatible.")
    for key, unit in (
        ("plant", b"day of year"),
        ("harvest", b"day of year"),
        ("tot.days", b"days"),
        ("harvested.area", b"km^2"),
        ("political.level", b""),
        ("index", b"index"),
    ):
        if (
            ds.variables[key].shape != SHAPE
            or ds.variables[key].dimensions != ("latitude", "longitude")
            or ds.variables[key].units != unit
        ):
            raise ValueError(f"Dimensions ou unité SAGE incorrectes pour {key}.")
    area = ds.variables["harvested.area"][:].astype(float)
    area[area == ds.variables["harvested.area"]._FillValue] = 0
    if np.any(~np.isfinite(area) | (area < 0)):
        raise ValueError("Surface récoltée invalide.")
    area *= 100  # km² to hectares
    valid = (area > 0) & (ds.variables["index"][:] != ds.variables["index"]._FillValue)
    start = ds.variables["plant"][:][valid]
    end = ds.variables["harvest"][:][valid]
    duration = ds.variables["tot.days"][:][valid]
    level = ds.variables["political.level"][:][valid]
    if not (
        np.all((start > 0) & (start <= 365) & (end > 0) & (end <= 365))
        and np.all((end - start) % 365 == duration)
        and np.all(np.isin(level, [1, 2, 3]))
    ):
        raise ValueError("Cycle agricole SAGE incohérent.")
    # Encode the ordered pair in 1..144. Zero means no identified growing season.
    pairs = np.zeros(SHAPE, dtype=np.uint8)
    precision = np.zeros_like(pairs)
    sow = np.searchsorted(MONTH_ENDS, start)
    harvest = np.searchsorted(MONTH_ENDS, end)
    pairs[valid] = np.where(sow == harvest, 0, 12 * sow + harvest + 1)
    precision[valid] = level
    return pairs, precision, area


def _wheat(a: Months, level_a: Months, b: Months, level_b: Months) -> Months:
    """One area layer covers both wheat seasons. Never count that area twice."""
    spring = np.where(a > 0, level_a, 0)
    winter = np.where(b > 0, level_b, 0)
    unresolved = (spring == winter) & (a != b)
    return np.where(unresolved, 0, np.where(spring > winter, a, b)).astype(np.uint8)


def _aggregate(pairs: Months, area: Areas) -> tuple[Months, Months, Areas]:
    """Retain a joint month pair only if it represents a strict majority of eligible ha."""
    h, w = pairs.shape
    if area.shape != pairs.shape or h % 6 or w % 6:
        raise ValueError("Grille incomplète.")
    y, x = np.nonzero(pairs)
    coarse = (y // 6) * (w // 6) + x // 6
    ha = area[y, x]
    keys, groups = np.unique(256 * coarse + pairs[y, x], return_inverse=True)
    by_pair = np.bincount(groups.ravel(), weights=ha)
    grid = keys // 256
    selected = by_pair > 0.5 * np.bincount(coarse, weights=ha)[grid]
    code = np.zeros(h * w // 36, dtype=np.int16)
    hectares = np.zeros(code.shape, dtype=float)
    code[grid[selected]] = keys[selected] % 256
    hectares[grid[selected]] = by_pair[selected]
    out = h // 6, w // 6
    start = np.where(code, (code - 1) // 12 + 1, 0).astype(np.uint8)
    end = np.where(code, (code - 1) % 12 + 1, 0).astype(np.uint8)
    return start.reshape(out), end.reshape(out), hectares.reshape(out)


@lru_cache(maxsize=1)
def _build(directory: Path) -> tuple[Maps, dict[str, Areas], Data]:
    maps: Maps = {}
    areas: dict[str, Areas] = {}
    stats: Data = {}
    for crop, name in CROPS.items():
        pairs, level, ha = _read(directory / (name + SUFFIX))
        if crop == "wheat":
            winter, precision, second = _read(directory / ("Wheat.Winter" + SUFFIX))
            if not np.array_equal(ha, second):
                raise ValueError("Les surfaces des deux fichiers blé diffèrent.")
            pairs = _wheat(pairs, level, winter, precision)
            del winter, precision, second
        start, end, weights = _aggregate(pairs, ha)
        maps[crop] = start, end
        areas[crop] = weights
        stats[crop] = dict(
            cells=int(np.count_nonzero(weights)),
            source_ha=float(ha.sum()),
            eligible_ha=float(ha[pairs > 0].sum()),
            kept_ha=float(weights.sum()),
        )
    meta = dict(
        source="Sacks, Deryng, Foley & Ramankutty (2010) · SAGE, Crop Calendar Dataset",
        version="SAGE-2010-unfilled-5min-v1",
        doi="https://doi.org/10.1111/j.1466-8238.2010.00551.x",
        documentation=BASE + "crop-readme.txt",
        area="Monfreda, Ramankutty & Foley (2008) · harvested area circa 2000, ha",
        files={k: dict(url=_url(k), sha256=v) for k, v in FILES.items()},
        method=(
            "Cycle principal de semis et récolte, majorité stricte des hectares admissibles. "
            "Blé sans doublon."
        ),
        limits="Calendriers régionaux fixes et surfaces historiques, sans reconstitution annuelle.",
        grid="0.5°, 360 × 720, NW first",
        stats=stats,
    )
    return maps, areas, meta


def _checked(directory: Path) -> tuple[Maps, dict[str, Areas], Data]:
    directory.mkdir(exist_ok=True, parents=True)
    for name in FILES:
        _source(directory, name)
    return _build(directory.resolve())


def collect(directory: Path) -> tuple[Maps, Data]:
    """Return pairs of monthly calendar rasters, north first, 1..12 or 0 if unsupported."""
    maps, _, meta = _checked(directory)
    return {k: (a.copy(), b.copy()) for k, (a, b) in maps.items()}, deepcopy(meta)


def weights(directory: Path) -> dict[str, Areas]:
    """Harvested hectares represented by the retained calendar in each pixel."""
    _, areas, _ = _checked(directory)
    return {k: v.copy() for k, v in areas.items()}
