"""Offline access to the pilot snapshot, georeferenced exports and NDVI previews."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import numpy as np
from numpy.typing import NDArray
from rasterio import Env
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.catalog import harvest
from orbitrisk.catalog.parcel_imagery import SIZE
from orbitrisk.timeseries import forecast, training

SNAPSHOT = Path(__file__).with_name("parcel_scenes.zip")
Data = dict[str, Any]
ByteGrid = NDArray[np.uint8]
LEGEND = [
    dict(value=v, color=c)
    for v, c in [
        (-1.0, "#29476b"),
        (0.0, "#9f7454"),
        (0.2, "#e2b780"),
        (0.4, "#ece4a0"),
        (0.6, "#96c65b"),
        (0.8, "#198156"),
        (1.0, "#06433f"),
    ]
]


def _grid(z: ZipFile, scene: Data) -> ByteGrid:
    key = scene["image_key"]
    content = z.read(f"ndvi/{key}")
    if hashlib.sha256(content).hexdigest() != scene["image_sha256"]:
        raise ValueError("Grille NDVI modifiée.")
    return np.frombuffer(content, dtype=np.uint8).reshape((SIZE, SIZE))


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read(f"{crop}.json")
    result: Data = json.loads(body)
    if result["crop"] != crop:
        raise ValueError("Culture inattendue.")
    return dict(**result, version=hashlib.sha256(body).hexdigest())


def image(crop: harvest.Crop, department: str, year: int) -> bytes:
    data = report(crop)
    scene = next(
        (
            s
            for t in data["sites"]
            if t["department"] == department
            for s in t["scenes"]
            if s["year"] == year
        ),
        None,
    )
    if not scene:
        raise KeyError("Site ou campagne absente.")
    with ZipFile(SNAPSHOT) as z:
        pixels = _grid(z, scene)
    points = [p["value"] for p in data["legend"]]
    colors = np.array([list(bytes.fromhex(c["color"][1:])) for c in data["legend"]])
    scale = np.arange(256) / 100 - 1
    lut = (
        np.stack([np.interp(scale, points, c) for c in colors.T], axis=-1).round().astype(np.uint8)
    )
    lut[255] = [198, 208, 220]
    with MemoryFile() as output:
        with output.open(
            driver="PNG",
            count=3,
            dtype="uint8",
            width=SIZE,
            height=SIZE,
            transform=Affine(*scene["transform"]),
        ) as dst:
            dst.write(lut[pixels].transpose(2, 0, 1))
        return bytes(output.read())


def _geotiff(z: ZipFile, scene: Data, crop: str) -> bytes:
    values = _grid(z, scene)
    packed = z.read(f"{crop}/{scene['image_key']}")
    if hashlib.sha256(packed).hexdigest() != scene["mask_sha256"]:
        raise ValueError("Masque de parcelles modifié.")
    mask = np.unpackbits(np.frombuffer(packed, dtype=np.uint8)).reshape(values.shape)
    with MemoryFile() as buf:
        with buf.open(
            driver="GTiff",
            width=SIZE,
            height=SIZE,
            count=2,
            dtype="uint8",
            nodata=255,
            crs=f"EPSG:{scene['crs']}",
            transform=Affine(*scene["transform"]),
            compress="deflate",
        ) as dst:
            dst.write(values, 1)
            dst.write(mask, 2)
            dst.scales = (0.01, 1.0)
            dst.offsets = (-1.0, 0.0)
            dst.set_band_description(1, "NDVI (DN * 0.01 - 1)")
            dst.set_band_description(2, "RPG interior (1 = inside)")
            dst.update_tags(scene=scene["scene_id"], crop=crop, date=scene["date"])
        return bytes(buf.read())


def save(z: ZipFile, name: str, content: bytes) -> None:
    compression = ZIP_STORED if name.endswith(".tif") else ZIP_DEFLATED
    z.writestr(ZipInfo(name), content, compress_type=compression)


def bundle(crop: harvest.Crop) -> bytes:
    data = report(crop)
    out = BytesIO()
    observations = []
    fields = []
    with Env(), ZipFile(SNAPSHOT) as source, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        provenance = source.read("sources.json")
        if hashlib.sha256(provenance).hexdigest() != data["sources_sha256"]:
            raise ValueError("Édition des sources différente du rapport.")
        save(archive, "sources.json", provenance)
        for site in data["sites"]:
            code = site["department"]
            for scene in site["scenes"]:
                observations.append(
                    dict(
                        department=code,
                        name=site["name"],
                        **{
                            k: scene[k]
                            for k in (
                                "year",
                                "date",
                                "scene_id",
                                "clear_pct",
                                "ndvi",
                                "crop_ndvi",
                                "pixels",
                                "total",
                                "eligible",
                                "reason",
                                "rpg_url",
                                "source_url",
                            )
                        },
                    )
                )
                for parcel in scene["parcels"]:
                    fields.append(
                        dict(
                            department=code,
                            year=scene["year"],
                            date=scene["date"],
                            **{k: parcel[k] for k in ("id", "code", "pixels", "total", "ndvi")},
                        )
                    )
                save(archive, f"rasters/{scene['image_key']}.tif", _geotiff(source, scene, crop))
        for name, rows in [("scenes", observations), ("parcels", fields)]:
            if rows:
                save(archive, name + ".csv", training._csv(list(rows[0]), rows))
        if test := data["backtest"]:
            predictions = test["rows"]
            save(archive, "predictions.csv", training._csv(list(predictions[0]), predictions))
            scores = [
                dict(year=y, method=k, **v)
                for y, group in {"all": test["scores"], **test["annual"]}.items()
                for k, v in group.items()
            ]
            save(archive, "scores.csv", training._csv(list(scores[0]), scores))
        save(
            archive,
            "LIRE.txt",
            (
                "Chaque GeoTIFF couvre un carré de 2,56 km, au pas de 10 m.\n"
                "Bande 1. NDVI = valeur brute × 0,01 − 1 (255 = absent).\n"
                "Bande 2. Masque RPG après retrait de 10 m (1 = dedans, 0 = dehors).\n"
                "Calcul avant arrondi. Identifiants RPG propres à chaque année.\n"
                "Rendements départementaux. Simulation rétrospective uniquement.\n"
                "Données Copernicus Sentinel modifiées (2018–2025) et RPG IGN / ASP.\n"
                "Voir sources.json pour les références et manifest.json pour les critères.\n"
            ).encode(),
        )
    return out.getvalue()
