"""Paired 20 m vegetation and moisture indices for the annual parcel windows."""

import hashlib
import math
from collections import defaultdict
from typing import Any
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray

from orbitrisk.catalog import parcel_imagery
from orbitrisk.catalog.parcel_sites import SITES, YEARS

Data = dict[str, Any]
Mask = NDArray[np.bool_]
Grid = NDArray[Any]
SIZE = parcel_imagery.SIZE
SIDE = SIZE // 2
MIN_VALID = 25
MIN_COVERAGE = 0.6


def _blocks(a: Grid) -> Grid:
    """Keep row/column first, followed by the four 10 m samples per 20 m cell."""
    return a.reshape(SIDE, 2, SIDE, 2).transpose(0, 2, 1, 3)


def mask(z: ZipFile, scene: Data, crop: str) -> Mask:
    """Verify the original 10 m grid and retain only complete 2 × 2 crop interiors."""
    key, year, epsg = scene["image_key"], scene["year"], scene["crs"]
    code = key.split("-", 1)[0]
    if (
        code not in SITES
        or year not in YEARS
        or key != f"{code}-{year}"
        or epsg not in (32630, 32631, 32632)
    ):
        raise ValueError("Site, année ou projection du masque RPG incompatible.")
    _, lon, lat = SITES[code]
    x, y = parcel_imagery._projection(epsg).transform(lon, lat)
    expected = [10, 0, round(x / 20) * 20 - 5 * SIZE, 0, -10, round(y / 20) * 20 + 5 * SIZE]
    if scene["transform"] != expected:
        raise ValueError("Grille du masque RPG décalée.")
    raw = z.read(f"{crop}/{key}")
    if len(raw) != SIZE * SIZE // 8 or hashlib.sha256(raw).hexdigest() != scene["mask_sha256"]:
        raise ValueError("Masque de parcelles incomplet ou modifié.")
    pixels = np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape(SIZE, SIZE)
    if int(pixels.sum()) != scene["total"]:
        raise ValueError("Effectif du masque RPG incohérent.")
    return np.asarray(_blocks(pixels).all(axis=(2, 3)), dtype=np.bool_)


def measure_maps(
    mask: Mask, red: Grid, nir: Grid, swir16: Grid, scl: Grid
) -> tuple[Data, NDArray[np.uint8]]:
    """Return statistics and 20 m NDVI/NDMI bands with reserved codes 254 and 255.

    The maps retain clear samples even when the observation is too sparse to
    summarize. Statistics come from the original indices before quantization.
    """
    if mask.shape != (SIDE, SIDE) or mask.dtype != np.bool_:
        raise ValueError("Masque de culture à 20 m invalide.")
    if any(b.shape != (SIZE, SIZE) for b in (red, nir, swir16, scl)):
        raise ValueError("Bandes Sentinel-2 non alignées.")
    clear = (
        np.isin(scl, [4, 5, 6])
        & np.isfinite(red)
        & np.isfinite(nir)
        & np.isfinite(swir16)
        & (red >= 0)
        & (nir >= 0)
        & (swir16 >= 0)
        & ((nir > 0) | (red > 0))
        & ((nir > 0) | (swir16 > 0))
    )
    valid = mask & _blocks(clear).all(axis=(2, 3))
    n, count = int(mask.sum()), int(valid.sum())
    status = "ok"
    if not n:
        status = "no_crop"
    elif n < MIN_VALID:
        status = "sparse"
    elif count < MIN_COVERAGE * n:
        status = "cloudy"
    elif count < MIN_VALID:
        status = "sparse"
    maps = np.full((2, SIDE, SIDE), 255, dtype=np.uint8)
    maps[:, mask] = 254
    ndvi = ndmi = None
    if count:
        # B11 repeats its native sample four times. For B04 and B08 take
        # the mean reflectance before computing each 20 m ratio.
        r, near_ir, swir = (
            _blocks(b)[valid].mean(axis=(1, 2), dtype=np.float64) for b in (red, nir, swir16)
        )
        vegetation = (near_ir - r) / (near_ir + r)
        moisture = (near_ir - swir) / (near_ir + swir)
        for band, values in zip(maps, (vegetation, moisture), strict=True):
            band[valid] = np.rint((values + 1) * 100).astype(np.uint8)
        if status == "ok":
            ndvi = round(float(vegetation.mean()), 6)
            ndmi = round(float(moisture.mean()), 6)
    observation = dict(
        pixels=n,
        valid_pixels=count,
        coverage_pct=round(100 * count / n, 2) if n else None,
        ndvi=ndvi,
        ndmi=ndmi,
        status=status,
    )
    return observation, maps


def measure(mask: Mask, red: Grid, nir: Grid, swir16: Grid, scl: Grid) -> Data:
    """Compute both indices on identical clear cells after aggregating reflectances."""
    return measure_maps(mask, red, nir, swir16, scl)[0]


def monthly(shots: list[Data]) -> Data:
    """Weight each usable half-month equally, irrespective of valid pixel count."""
    valid = [s for s in shots if s["status"] == "ok"]
    return dict(
        count=len(valid),
        **{
            key: round(math.fsum(s[key] for s in valid) / len(valid), 6) if valid else None
            for key in ("ndvi", "ndmi")
        },
    )


def anomalies(seasons: list[Data]) -> None:
    """Add backward-looking anomalies in place for one site and one crop."""
    history: dict[int, list[tuple[float, float]]] = defaultdict(list)
    seen: set[tuple[int, int]] = set()
    for season in sorted(seasons, key=lambda s: s["year"]):
        for row in season["months"]:
            key = (season["year"], row["month"])
            if key in seen:
                raise ValueError("Mois de campagne dupliqué.")
            seen.add(key)
            past = history[row["month"]]
            row.update(baseline_years=len(past), ndvi_delta=None, ndmi_delta=None)
            ndvi, ndmi = row["ndvi"], row["ndmi"]
            if ndvi is None or ndmi is None:
                continue
            if len(past) >= 2:
                for i, index in enumerate(("ndvi", "ndmi")):
                    mean = math.fsum(pair[i] for pair in past) / len(past)
                    row[index + "_delta"] = round(row[index] - mean, 6)
            past.append((ndvi, ndmi))
