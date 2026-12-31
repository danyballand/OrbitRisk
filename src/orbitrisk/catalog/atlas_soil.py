"""Static ISRIC SoilGrids mean predictions for the top 0–5 cm of mineral soil.

Retrieve matched WGS84 GeoTIFFs using the official WCS subset service. All
five source integers divide by 10 to obtain pH in water, mass percentages
of clay, sand and silt, and organic carbon concentration in g/kg.

https://docs.isric.org/globaldata/soilgrids/wcs.html
https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html
"""

import hashlib
import math
import time
from collections.abc import Callable
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import urlopen

import numpy as np
from numpy.typing import NDArray
from rasterio.features import geometry_mask
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from shapely.geometry.base import BaseGeometry

ROOT = Path("data/cache/atlas/soil")
SOURCE = "https://isric.org/explore/soilgrids"
CRS = "http://www.opengis.net/def/crs/EPSG/0/4326"
LAYERS = {"ph": "phh2o", "clay": "clay", "sand": "sand", "silt": "silt", "soc": "soc"}
RESOLUTION_M = 250
MAX_BYTES = 12_000_000
CACHE_BYTES = 450_000_000
Progress = Callable[[str], None]
Image = NDArray[np.int16]


def _url(layer: str, transform: Affine, width: int, height: int) -> str:
    west, north = transform.c, transform.f
    east, south = west + width * transform.a, north + height * transform.e
    return (
        f"https://maps.isric.org/mapserv?map=/map/{layer}.map&SERVICE=WCS&VERSION=2.0.1"
        f"&REQUEST=GetCoverage&COVERAGEID={layer}_0-5cm_mean"
        f"&FORMAT=GEOTIFF_INT16&SUBSETTINGCRS={CRS}&OUTPUTCRS={CRS}"
        f"&SUBSET=X({west:.10f},{east:.10f})&SUBSET=Y({south:.10f},{north:.10f})"
        f"&SCALESIZE=x({width}),y({height})"
    )


def _download(url: str) -> bytes:
    time.sleep(0.5)
    with urlopen(url, timeout=45) as response:
        return bytes(response.read(MAX_BYTES + 1))


def _read(url: str, shape: tuple[int, int], transform: Affine) -> tuple[Image, str]:
    key = hashlib.sha256(url.encode()).hexdigest()
    cached = next(ROOT.glob(f"{key}-*.tif"), None)
    if cached:
        with cached.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    else:
        raw = _download(url)
    if len(raw) > MAX_BYTES:
        raise ValueError("Extrait SoilGrids trop volumineux.")
    digest = hashlib.sha256(raw).hexdigest()
    path = ROOT / f"{key}-{digest}.tif"
    if cached and cached != path:
        raise ValueError("Empreinte SoilGrids incorrecte.")
    with MemoryFile(raw) as image, image.open(driver="GTiff") as src:
        if (
            src.shape != shape
            or src.dtypes != ("int16",)
            or src.crs != "EPSG:4326"
            or not src.transform.almost_equals(transform, precision=1e-8)
        ):
            raise ValueError("Grille SoilGrids incompatible.")
        values: Image = src.read(1, masked=True).filled(-32768)
    if not cached and sum(p.stat().st_size for p in ROOT.glob("*.tif")) + len(raw) <= CACHE_BYTES:
        ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            temp = Path(tmp.name)
            try:
                tmp.write(raw)
                tmp.close()
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
    return values, digest


def _means(images: dict[str, Image], inside: NDArray[np.bool_], side: int) -> dict[str, Any]:
    """Keep the same sample centres for all properties, including at the coast."""
    h, w = inside.shape
    valid = inside.copy()
    # WCS can return zero outside its footprint without a TIFF nodata tag.
    valid &= (images["ph"] > 0) & (images["ph"] <= 140)
    valid &= (images["soc"] > 0) & (images["soc"] <= 10_000)
    texture = np.zeros(inside.shape, dtype=np.int32)
    for key in ("clay", "sand", "silt"):
        valid &= (images[key] >= 0) & (images[key] <= 1000)
        texture += images[key]
    # The three fractions are rounded independently to whole g/kg.
    valid &= (texture >= 999) & (texture <= 1001)

    def totals(values: NDArray[Any]) -> NDArray[np.int64]:
        total: NDArray[np.int64] = values.reshape(h // side, side, w // side, side).sum(
            axis=(1, 3), dtype=np.int64
        )
        return total

    def ratio(a: NDArray[np.int64], b: NDArray[np.int64]) -> NDArray[np.float64]:
        result = np.full(a.shape, np.nan)
        np.divide(a, b, out=result, where=b > 0)
        return result

    samples = totals(valid)
    return dict(
        samples=samples,
        coverage=ratio(samples * 100, totals(inside)),
        **{
            key: ratio(totals(np.where(valid, image, 0)), samples * 10)
            for key, image in images.items()
        },
    )


def soil(
    zone: BaseGeometry,
    west: float,
    north: float,
    step: float,
    width: int,
    height: int,
    progress: Progress,
) -> dict[str, Any]:
    """Return one static mean per cell with an equal-angle sample grid."""
    if (
        zone.is_empty
        or not zone.is_valid
        or zone.area <= 0
        or not all(math.isfinite(x) for x in (west, north, step))
        or type(width) is not int
        or type(height) is not int
        or min(width, height, step) <= 0
        or width * height > 23_000
        or max(width, height) * step > 6 + step + 1e-10
        or not (-180 <= west < west + width * step <= 180 + 1e-10)
        or not (-90 - 1e-10 <= north - height * step < north <= 90)
    ):
        raise ValueError("Grille SoilGrids incompatible.")
    side = max(1, round(step * 111_320 / RESOLUTION_M))
    if width * height * side**2 > 5_200_000:
        raise ValueError("Emprise SoilGrids trop grande.")
    shape = height * side, width * side
    spacing = step / side
    transform = Affine(spacing, 0, west, 0, -spacing, north)
    inside = geometry_mask([zone], out_shape=shape, transform=transform, invert=True)
    if not inside.any():
        raise ValueError("Aucun centre d’échantillon SoilGrids dans la zone.")
    images = {}
    requests = {}
    for key, layer in LAYERS.items():
        progress(f"SoilGrids · {layer} · 0–5 cm")
        url = _url(layer, transform, shape[1], shape[0])
        images[key], digest = _read(url, shape, transform)
        requests[key] = dict(url=url, sha256=digest)
    progress("Calcul des moyennes des propriétés du sol")
    return dict(
        **_means(images, inside, side),
        source="ISRIC · SoilGrids 2.0 · CC BY 4.0",
        url=SOURCE,
        resolution_m=RESOLUTION_M,
        depth_cm=[0, 5],
        sample_step_deg=spacing,
        units=dict(ph="pH", clay="%", sand="%", silt="%", soc="g/kg"),
        requests=requests,
    )
