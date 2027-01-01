"""Access fixed-field trajectories and export the aligned annual grids."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, get_args
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.catalog import fields, harvest, parcel_scenes
from orbitrisk.catalog.parcel_imagery import SIZE
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import YEARS
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast
from orbitrisk.timeseries import parcel_change as change

Data = dict[str, Any]
Labels = NDArray[np.uint16]
Grid = NDArray[np.uint8]
SNAPSHOT = Path(__file__).with_suffix(".zip")


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read(crop + ".json")
    data: Data = json.loads(body)
    if data["crop"] != crop or data["schema"] != 1 or data["years"] != list(YEARS):
        raise ValueError("Édition des trajectoires parcellaires incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def labels(z: ZipFile, path: str, digest: str) -> Labels:
    return np.frombuffer(fields._verified(z, path, digest), dtype="<u2").reshape(SIZE, SIZE)


def sources() -> dict[str, dict[harvest.Crop, Data]]:
    sites: dict[str, dict[harvest.Crop, Data]] = {}
    for crop in get_args(harvest.Crop):
        for site in parcel_scenes.report(crop)["sites"]:
            sites.setdefault(site["department"], {})[crop] = site
    return sites


def stack(z: ZipFile, site: dict[harvest.Crop, Data]) -> tuple[list[Data], Grid, Grid]:
    scenes: list[Data] = next(iter(site.values()))["scenes"]
    if [r["year"] for r in scenes] != list(YEARS) or any(
        not r["date"].startswith(f"{r['year']}-05-") for r in scenes
    ):
        raise ValueError("Série annuelle incomplète.")
    ndvi = np.stack([parcel_scenes._grid(z, scene) for scene in scenes])
    masks = np.zeros_like(ndvi)
    for i, scene in enumerate(scenes):
        if any(scenes[-1][k] != scene[k] for k in ("transform", "crs")):
            raise ValueError("Les grilles Sentinel-2 ne sont pas alignées.")
        for crop, entry in site.items():
            current = entry["scenes"][i]
            if any(
                current[k] != scene[k]
                for k in (
                    "image_key",
                    "date",
                    "crs",
                    "transform",
                    "image_sha256",
                    "scene_id",
                    "year",
                )
            ):
                raise ValueError("Les cultures ne décrivent pas la même acquisition.")
            path = crop + "/" + scene["image_key"]
            raw = fields._verified(z, path, current["mask_sha256"])
            mask = (
                np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape(SIZE, SIZE).astype(bool)
            )
            if int(mask.sum()) != current["total"] or np.any(masks[i, mask]):
                raise ValueError("Effectifs ou chevauchement de cultures invalides.")
            masks[i, mask] = change.CROPS.index(crop) + 1
    return scenes, ndvi, masks


def _raster(scenes: list[Data], ndvi: Grid, masks: Grid, reference: Labels) -> bytes:
    with MemoryFile() as output:
        with output.open(
            driver="GTiff",
            width=SIZE,
            height=SIZE,
            count=1 + 2 * len(scenes),
            dtype="uint16",
            compress="deflate",
            crs=f"EPSG:{scenes[0]['crs']}",
            transform=Affine(*scenes[0]["transform"]),
            nodata=65535,
        ) as dst:
            dst.write(reference, 1)
            dst.set_band_description(1, "RPG 2025 field index")
            for i, scene in enumerate(scenes):
                band = 2 * i + 2
                dst.write(np.where(ndvi[i] == 255, 65535, ndvi[i].astype("uint16")), band)
                dst.set_band_description(band, "NDVI " + scene["date"])
                dst.update_tags(band, scene=scene["scene_id"])
                dst.write(masks[i].astype("uint16"), band + 1)
                dst.set_band_description(band + 1, "RPG " + str(scene["year"]))
            dst.scales = (1.0,) + (0.01, 1.0) * len(scenes)
            dst.offsets = (0.0,) + (-1.0, 0.0) * len(scenes)
        return bytes(output.read())


README = """OrbitRisk · Suivi des emprises agricoles 2025, mai 2018 à mai 2025

observations.csv contient une ligne par département pilote, parcelle de 2025
et année. L’identifiant RPG appartient à 2025 uniquement. Le contour de référence
est l’intérieur après retrait de 10 m et découpe au bord de la fenêtre.
Le code de la culture de référence ne s’applique pas aux autres années.
dominant indique la culture couvrant au moins 70 % de l’emprise parmi les cinq
familles suivies. share_pct est la part de la culture de référence.
ndvi est la moyenne des pixels clairs sur l’emprise fixe, toutes cultures confondues.

rotation signale deux déclarations dominantes différentes, sans conclusion sur
la durée du changement. unknown indique une dominance indéterminée. unavailable
indique une emprise ou une qualité de comparaison insuffisante. initial marque 2018.
À dominante identique, before, after et delta portent sur les seuls pixels
de cette culture clairs les deux années, au moins 25 pixels et 70 % de l’emprise.
Les prises doivent être à 10 jours d’écart au plus dans le mois de mai. drop et
rise signalent un écart absolu d’au moins 0,15 de NDVI. stable indique un écart
plus faible. Ces seuils sont exploratoires. Ils ne mesurent pas le rendement.

Chaque GeoTIFF couvre 256 × 256 pixels de 10 m. La première bande donne le
numéro field local de l’emprise fixe, 0 hors des emprises sélectionnées.
Suivent huit paires de bandes chronologiques, NDVI puis culture RPG
déclarée au centre de chaque pixel. NDVI = valeur brute × 0,01 − 1. Absence = 65535.
Classes RPG après retrait des bords, 0 hors des cinq masques, 1 vigne, 2 blé
tendre, 3 maïs, 4 pomme de terre, 5 carotte. Les contours SVG de manifest.json
servent uniquement à l’affichage. Les mesures reposent sur les pixels.
Les grilles labels contiennent aussi la première bande brute, uint16 petit-boutiste.
Données Copernicus Sentinel modifiées et RPG IGN / ASP. Voir sources.json.
"""


@lru_cache(maxsize=5)
def _export(crop: harvest.Crop, version: str) -> bytes:
    data = report(crop)
    current = sources()
    if data["inputs"] != {
        key: parcel_scenes.report(key)["version"] for key in get_args(harvest.Crop)
    }:
        raise ValueError("Édition des scènes parcellaires incompatible.")
    output = BytesIO()
    rows = []
    with ZipFile(SNAPSHOT) as db, ZipFile(parcel_scenes.SNAPSHOT) as src, ZipFile(output, "w") as z:
        save(z, "manifest.json", forecast._json(data))
        save(z, "sources.json", fields._verified(src, "sources.json", data["sources_sha256"]))
        save(z, "LIRE.txt", README.encode())
        for site in data["sites"]:
            code = site["department"]
            grid = labels(db, site["mask_key"], site["mask_sha256"])
            save(z, site["mask_key"], grid.tobytes())
            stack_data = stack(src, current[code])
            save(z, f"rasters/{code}.tif", _raster(*stack_data, grid))
            for parcel in site["parcels"]:
                info = {k: parcel[k] for k in ("field", "id", "total", "code")}
                previous = None
                for row in parcel["seasons"]:
                    rows.append(
                        dict(
                            crop=crop,
                            department=code,
                            name=site["name"],
                            previous_dominant=previous,
                            **info,
                            **row,
                        )
                    )
                    previous = row["dominant"]
        save(z, "observations.csv", csv_table(rows))
        save(
            z,
            "changes.csv",
            csv_table([r for r in rows if r["status"] in ("rotation", "rise", "drop")]),
        )
        save(z, "annual.csv", csv_table([dict(year=y, **s) for y, s in data["annual"].items()]))
    with ZipFile(output, "a") as checked:
        hashes = {
            name: hashlib.sha256(checked.read(name)).hexdigest() for name in checked.namelist()
        }
        save(checked, "sha256.json", forecast._json(hashes))
    return output.getvalue()


def bundle(crop: harvest.Crop) -> bytes:
    return _export(crop, report(crop)["version"])
