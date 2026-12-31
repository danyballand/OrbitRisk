"""Monthly departmental NDVI estimates from NASA's indexed GIBS browse tiles.

The WMTS grid is EPSG:4326, top left (-180, 90), 512 pixels per tile.
https://nasa-gibs.github.io/gibs-api-docs/access-advanced-topics/
"""

import hashlib
import time
import warnings
from collections.abc import Callable
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, TypeVar
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from xml.etree import ElementTree

import numpy as np
from numpy.typing import NDArray
from rasterio.errors import NotGeoreferencedWarning
from rasterio.features import rasterize
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog.harvest import DEPARTMENTS

ROOT = Path("data/cache/training/ndvi")
GIBS = "https://gibs.earthdata.nasa.gov"
LAYER = "MODIS_Aqua_L3_NDVI_Monthly"
BASE = f"{GIBS}/wmts/epsg4326/best/{LAYER}/default"
COLORMAP = f"{GIBS}/colormaps/v1.3/MODIS_L3_NDVI.xml"
COLORMAP_SHA256 = "3cf93d3486be812170d41374bc489cc9614c6235e9b36d990e0b648d127eada6"
FIRST, LAST = 2009, 2025
MONTHS = (1, 2, 3, 4, 5, 6)
SIDE = 512
STEP = 9 / SIDE
MAX_BYTES = 320_000
T = TypeVar("T")
Palette = tuple[dict[int, tuple[int, ...]], NDArray[np.float64]]


def _download(url: str) -> bytes:
    for delay in (0.15, 2, 5):
        time.sleep(delay)
        try:
            with urlopen(url, timeout=30) as response:
                return bytes(response.read(MAX_BYTES + 1))
        except (URLError, TimeoutError) as exc:
            if delay == 5 or (isinstance(exc, HTTPError) and exc.code < 500):
                raise
    raise RuntimeError("Échec du téléchargement GIBS.")


def _read(name: str, url: str, decode: Callable[[bytes], T]) -> tuple[T, dict[str, str]]:
    ext = url.rsplit(".", 1)[-1]
    cached = next(ROOT.glob(f"{name}-*.{ext}"), None)
    if cached:
        with cached.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    else:
        raw = _download(url)
    if len(raw) > MAX_BYTES:
        raise ValueError("Réponse GIBS trop volumineuse.")
    digest = hashlib.sha256(raw).hexdigest()
    path = ROOT / f"{name}-{digest}.{ext}"
    if cached and cached != path:
        raise ValueError("Empreinte GIBS incorrecte.")
    result = decode(raw)
    if not cached:
        ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            tmp.write(raw)
        Path(tmp.name).replace(path)
    return result, dict(url=url, sha256=digest)


def _palette(raw: bytes) -> Palette:
    # Pin NASA's exact interval and transparency definitions. A changed legend
    # must be reviewed before combining newer tiles with the historic cache.
    if hashlib.sha256(raw).hexdigest() != COLORMAP_SHA256:
        raise ValueError("Légende NDVI de la NASA non reconnue.")
    colors = {}
    values = np.full(256, np.nan)
    for entry in ElementTree.fromstring(raw).iter("ColorMapEntry"):
        i = int(entry.attrib["ref"])
        rgb = tuple(map(int, entry.attrib["rgb"].split(",")))
        opaque = entry.attrib["transparent"] == "false"
        colors[i] = (*rgb, 255 if opaque else 0)
        if opaque:
            lo, hi = map(float, entry.attrib["value"][1:-1].split(","))
            values[i] = (lo + hi) / 2
    return colors, values


def _decode(raw: bytes, palette: Palette) -> NDArray[np.float64]:
    colors, values = palette
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with MemoryFile(raw) as image, image.open(driver="PNG") as tile:
            if tile.shape != (SIDE, SIDE) or tile.dtypes != ("uint8",):
                raise ValueError("Format de tuile NDVI inattendu.")
            actual = tile.colormap(1)
            pixels: NDArray[np.uint8] = tile.read(1)
            if pixels.max() >= len(colors) or any(
                actual.get(i) != rgba for i, rgba in colors.items()
            ):
                raise ValueError("Palette ou indice NDVI incompatible.")
    decoded: NDArray[np.float64] = values[pixels]
    return decoded


def collect(zones: dict[str, BaseGeometry]) -> dict[str, Any]:
    """Keep low coverage observations. The training cohort applies its own thresholds."""
    bounds = box(-9, 36, 18, 54)
    if (
        not zones
        or not zones.keys() <= DEPARTMENTS
        or any(not g.is_valid or g.area <= 0 or not bounds.covers(g) for g in zones.values())
    ):
        raise ValueError("Contours départementaux incompatibles avec la grille NDVI.")
    palette, legend = _read("MODIS_L3_NDVI", COLORMAP, _palette)
    codes = sorted(zones)
    size = len(codes) + 1
    dates = [(y, m) for y in range(FIRST, LAST + 1) for m in MONTHS]
    paired = [t > 0 and dates[t - 1] == (y, m - 1) for t, (y, m) in enumerate(dates)]
    inside = np.zeros(size)
    covered = np.zeros((len(dates), size))
    totals = np.zeros_like(covered)
    samples = np.zeros_like(covered, dtype=np.int64)
    pair_covered = np.zeros_like(covered)
    pair_totals = np.zeros_like(covered)
    pair_samples = np.zeros_like(samples)
    requests = []
    for row in (4, 5):
        for col in (19, 20, 21):
            west, north = -180 + 9 * col, 90 - 9 * row
            tile = box(west, north - 9, west + 9, north)
            shapes = [(zones[c], i) for i, c in enumerate(codes, 1) if tile.intersects(zones[c])]
            if not shapes:
                continue
            transform = Affine(STEP, 0, west, 0, -STEP, north)
            grid = rasterize(shapes, (SIDE, SIDE), transform=transform, dtype="uint8")
            y, x = np.nonzero(grid)
            if not y.size:
                continue
            ids = grid[y, x]
            weight = np.cos(np.deg2rad(north - (y + 0.5) * STEP))
            inside += np.bincount(ids, weights=weight, minlength=size)
            previous = None
            for t, (year, month) in enumerate(dates):
                date = f"{year}-{month:02}-01"
                url = f"{BASE}/{date}/1km/5/{row}/{col}.png"
                values, info = _read(
                    f"{date}-5-{row}-{col}", url, lambda raw: _decode(raw, palette)
                )
                requests.append(info)
                points = values[y, x]
                valid = np.isfinite(points)
                labels, weights = ids[valid], weight[valid]
                samples[t] += np.bincount(labels, minlength=size)
                covered[t] += np.bincount(labels, weights=weights, minlength=size)
                totals[t] += np.bincount(labels, weights=weights * points[valid], minlength=size)
                # Differences of monthly means also reflect changing pixel support.
                # Pair individual centres within this tile before pooling across tiles.
                if paired[t] and previous is not None:
                    common = valid & np.isfinite(previous)
                    labels, weights = ids[common], weight[common]
                    change = points[common] - previous[common]
                    pair_samples[t] += np.bincount(labels, minlength=size)
                    pair_covered[t] += np.bincount(labels, weights=weights, minlength=size)
                    pair_totals[t] += np.bincount(labels, weights=weights * change, minlength=size)
                previous = points

    records = []
    for i, code in enumerate(codes, 1):
        for t, (year, month) in enumerate(dates):
            support = covered[t, i]
            shared = pair_covered[t, i]
            records.append(
                dict(
                    department=code,
                    year=year,
                    month=month,
                    samples=int(samples[t, i]),
                    coverage=round(float(100 * support / inside[i]), 6) if inside[i] else None,
                    ndvi=round(float(totals[t, i] / support), 6) if support else None,
                    pair_samples=int(pair_samples[t, i]),
                    pair_coverage=(
                        round(float(100 * shared / inside[i]), 6)
                        if paired[t] and inside[i]
                        else None
                    ),
                    delta=round(float(pair_totals[t, i] / shared), 6) if shared else None,
                )
            )
    meta = dict(
        source="NASA EOSDIS GIBS · Aqua MODIS · MYD13A3",
        url=f"{GIBS}/layer-metadata/v1.0/{LAYER}.json",
        start=FIRST,
        end=LAST,
        months=list(MONTHS),
        layer=LAYER,
        matrix="EPSG:4326 / 1km / 5",
        sample_step_deg=STEP,
        units=dict(ndvi="1", coverage="%", delta="1", pair_coverage="%"),
        method=(
            "NDVI mensuel approximatif des images GIBS, sans masque agricole ni contrôle "
            "qualité natif. Centres des pixels dans chaque département, pas de 9°/512. "
            "Milieux des classes opaques (largeur 0,005, 0,0075 ou 0,01), NDVI nul, négatif ou "
            "absent exclu. Moyenne et couverture pondérées par le cosinus de la latitude. "
            "La couverture rapporte le poids des centres valides à celui de tous les centres. "
            "De février à juin, la variation est la moyenne pondérée des écarts au mois "
            "précédent sur les centres valides les deux mois. La couverture commune rapporte "
            "leur poids à celui de tous les centres du département."
        ),
        palette=legend,
        requests=requests,
    )
    return dict(meta=meta, records=records)
