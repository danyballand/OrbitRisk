"""Offline seasonal observations, pixel previews and georeferenced exports."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Literal
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray
from rasterio import Env
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.catalog.parcel_scenes import LEGEND, save
from orbitrisk.catalog.season_metrics import SIDE
from orbitrisk.timeseries import forecast, training

SNAPSHOT = Path(__file__).with_name("season.zip")
Crop = Literal["wheat", "wine"]
Index = Literal["ndvi", "ndmi"]
Data = dict[str, Any]
Grid = NDArray[np.uint8]
LEGENDS: dict[str, list[Data]] = {
    "ndvi": LEGEND,
    "ndmi": [
        {"value": -0.5, "color": "#9f542b"},
        {"value": 0.0, "color": "#e8deb9"},
        {"value": 0.5, "color": "#087786"},
    ],
}


@lru_cache(maxsize=2)
def report(crop: Crop) -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read(f"{crop}.json")
    result: Data = json.loads(body)
    if result["crop"] != crop or result["schema"] != 1:
        raise ValueError("Édition saisonnière incompatible.")
    return dict(**result, version=hashlib.sha256(body).hexdigest())


def _grid(z: ZipFile, shot: Data) -> Grid:
    raw = z.read(shot["key"])
    if hashlib.sha256(raw).hexdigest() != shot["sha256"]:
        raise ValueError("Image saisonnière modifiée.")
    return np.frombuffer(raw, dtype=np.uint8).reshape((2, SIDE, SIDE))


def image(crop: Crop, code: str, year: int, month: int, half: int, index: Index) -> bytes:
    shot = next(
        (
            obs
            for site in report(crop)["sites"]
            if site["code"] == code
            for season in site["seasons"]
            if season["year"] == year
            for row in season["months"]
            if row["month"] == month
            for obs in row["shots"]
            if obs["half"] == half and obs["scene_id"]
        ),
        None,
    )
    if not shot:
        raise KeyError("Aucune acquisition à cette date.")
    with ZipFile(SNAPSHOT) as source:
        raster = _grid(source, shot)[int(index == "ndmi")]
    stops = LEGENDS[index]
    points = [p["value"] for p in stops]
    colors = np.array([list(bytes.fromhex(str(p["color"])[1:])) for p in stops])
    lut = np.full((256, 4), 255, dtype=np.uint8)
    for channel, values in enumerate(colors.T):
        lut[:, channel] = np.interp(np.arange(256) / 100 - 1, points, values).round()
    lut[254, :3] = [165, 177, 189]
    lut[255, 3] = 0
    with MemoryFile() as output:
        with output.open(
            driver="PNG",
            width=SIDE,
            height=SIDE,
            count=4,
            dtype="uint8",
            transform=Affine(20, 0, 0, 0, -20, 0),
        ) as dst:
            dst.write(lut[raster].transpose(2, 0, 1))
        return bytes(output.read())


def _geotiff(source: ZipFile, season: Data) -> bytes:
    """One stack per year, fixed slots even when an acquisition is missing."""
    shots = [s for month in season["months"] for s in month["shots"]]
    total = 2 * len(shots) + 1
    with MemoryFile() as buf:
        with buf.open(
            driver="GTiff",
            width=SIDE,
            height=SIDE,
            count=total,
            dtype="uint8",
            transform=Affine(*season["transform"]),
            crs=f"EPSG:{season['crs']}",
            nodata=255,
            compress="deflate",
            interleave="band",
        ) as dst:
            dst.scales = (0.01,) * (total - 1) + (1.0,)
            dst.offsets = (-1.0,) * (total - 1) + (0.0,)
            mask = None
            for i, shot in enumerate(shots):
                if shot["scene_id"]:
                    grid = _grid(source, shot)
                    mask = (grid[0] != 255).astype(np.uint8)
                else:
                    grid = np.full((2, SIDE, SIDE), 255, dtype=np.uint8)
                for k, band in enumerate(("NDVI", "NDMI")):
                    pos = i * 2 + k + 1
                    dst.write(np.where(grid[k] < 254, grid[k], np.uint8(255)), pos)
                    dst.set_band_description(pos, f"{band} {shot['date'] or 'absent'}")
                    dst.update_tags(pos, scene_id=shot["scene_id"] or "", status=shot["status"])
            if mask is None:
                raise ValueError("Saison sans acquisition.")
            dst.write(mask, total)
            dst.set_band_description(total, "RPG")
        return bytes(buf.read())


def bundle(crop: Crop) -> bytes:
    data = report(crop)
    out = BytesIO()
    observations = []
    months = []
    with Env(), ZipFile(SNAPSHOT) as source, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        meta = source.read(f"{crop}/sources.json")
        if hashlib.sha256(meta).hexdigest() != data["sources_sha256"]:
            raise ValueError("Version des sources incompatible.")
        save(archive, "sources.json", meta)
        for site in data["sites"]:
            code = site["code"]
            for season in site["seasons"]:
                year = season["year"]
                save(archive, f"rasters/{code}-{year}.tif", _geotiff(source, season))
                for row in season["months"]:
                    key = dict(department=code, name=site["name"], year=year)
                    months.append({**key, **{k: v for k, v in row.items() if k != "shots"}})
                    for shot in row["shots"]:
                        observations.append(dict(**key, month=row["month"], **shot))
        predictions = []
        scores = []
        for horizon in data["backtest"]["horizons"]:
            for prediction in horizon["rows"]:
                predictions.append(dict(horizon=horizon["month"], **prediction))
            for method, metrics in horizon["scores"].items():
                scores.append(dict(as_of=horizon["month"], method=method, **metrics))
        for filename, rows in [
            ("observations", observations),
            ("months", months),
            ("predictions", predictions),
            ("scores", scores),
        ]:
            if rows:
                save(archive, filename + ".csv", training._csv(list(rows[0]), rows))
        save(
            archive,
            "LIRE.txt",
            (
                "Départements à lire comme du texte. Deux créneaux par mois, de mars à août.\n"
                "GeoTIFF 20 m en UTM. Bandes 1 à 24 par quinzaine, NDVI puis NDMI.\n"
                "Indices = valeur brute × 0,01 − 1. Absent 255. Bande 25 = masque RPG (0/1).\n"
                "Les pixels clairs restent visibles même si leur nombre est insuffisant.\n"
                "Seules les observations ok contribuent aux séries, avant arrondi des cartes.\n"
                "Rendements départementaux et simulations rétrospectives. RPG connu après coup.\n"
                "Données Copernicus Sentinel modifiées (2018–2025), RPG IGN/ASP et TerraClimate.\n"
                "Voir sources.json pour les références et manifest.json pour les critères.\n"
            ).encode(),
        )
    return out.getvalue()
