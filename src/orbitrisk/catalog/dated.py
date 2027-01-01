"""Read the July information sets. Never serve a map for a superseded or undated slot."""

import hashlib
import json
from datetime import date
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.catalog import fields, harvest, season
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.season_metrics import SIDE
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import dated as replay
from orbitrisk.timeseries import forecast

SNAPSHOT = Path(__file__).with_name("dated.zip")
Data = dict[str, Any]


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read(crop + ".json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != crop:
        raise ValueError("Édition des prévisions datées incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def image(
    crop: harvest.Crop, code: str, year: int, half: int, position: int, index: season.Index
) -> bytes:
    shot = next(
        (
            shot
            for s in report(crop)["sites"]
            if s["code"] == code
            for y in s["seasons"]
            if y["year"] == year
            for shot in y["shots"]
            if shot["half"] == half
        ),
        None,
    )
    if (
        not shot
        or position not in (0, 1, 2)
        or not shot["visible"]
        or not replay.known(shot["available"], date.fromisoformat(shot["date"]), date(year, 7, 1))
    ):
        raise KeyError("Image non disponible.")
    window = shot["windows"][position]
    with ZipFile(SNAPSHOT) as z:
        band = fields._grid(z, window)[int(index == "ndmi")]
    with MemoryFile() as output:
        with output.open(
            driver="PNG",
            width=SIDE,
            height=SIDE,
            count=4,
            dtype="uint8",
            transform=Affine(20, 0, 0, 0, -20, 0),
        ) as dst:
            dst.write(fields._palette(index)[band].transpose(2, 0, 1))
        return bytes(output.read())


def predictions(data: Data) -> list[Data]:
    rows = []
    for site in data["sites"]:
        for r in site["seasons"]:
            signal = r["signal"] or {}
            row = dict(
                crop=data["crop"],
                department=site["code"],
                name=site["name"],
                region=site["region"],
                year=r["year"],
                as_of=r["as_of"],
                history=" ".join(map(str, r["history"])),
                pairs=sum(s["paired"] for s in r["shots"]),
                reason=r["reason"],
                temp_c=r["weather"]["temp_c"],
                temp_delta=signal.get("temp_delta"),
                hot=signal.get("hot"),
                actual=r["actual"],
                change_pct=r["change_pct"],
                model_reason=r["model_reason"],
            )
            for scope in replay.MODELS:
                for k in ("ndvi", "ndmi", "ndvi_delta", "ndmi_delta", "alert"):
                    row[scope + "_" + k] = signal.get(scope, {}).get(k)
            row.update(r["model"] or {})
            rows.append(row)
    return rows


def decisions(data: Data) -> list[Data]:
    rows = []
    for site in data["sites"]:
        for y in site["seasons"]:
            for shot in y["shots"]:
                for pos, z in enumerate(site["zones"]):
                    w = shot["windows"][pos] if shot["visible"] else {}
                    rows.append(
                        dict(
                            department=site["code"],
                            name=site["name"],
                            as_of=y["as_of"],
                            position=pos,
                            lon=z["lon"],
                            lat=z["lat"],
                            half=shot["half"],
                            date=shot["date"],
                            scene_id=shot["scene_id"],
                            available=shot["available"],
                            visible=shot["visible"],
                            paired=shot["paired"],
                            reason=shot["reason"],
                            status=w.get("status"),
                            coverage_pct=w.get("coverage_pct"),
                            ndvi=w.get("ndvi"),
                            ndmi=w.get("ndmi"),
                        )
                    )
    return rows


def scores(data: Data) -> list[Data]:
    rows = []
    for scope, stats in ({"all": data["summary"]} | data["annual"]).items():
        for method, counts in stats["methods"].items():
            rows.append(
                dict(
                    crop=data["crop"],
                    year=scope,
                    method=method,
                    **{k: stats[k] for k in ("total", "eligible", "n", "positives", "model_n")},
                    **counts,
                    **{"brier_" + k: v for k, v in stats["brier"].items()},
                )
            )
    return rows


README = """OrbitRisk · Rejeu au 1er juillet, 2022–2025
Les indicateurs territoriaux sont calculés avant toute lecture des rendements
de test. Ils sont communs aux cinq cultures. Les colonnes actual et change_pct
mesurent ensuite la baisse départementale par rapport aux cinq récoltes
précédentes. Une valeur vide ne vaut pas zéro.

predictions.csv indique les années de référence, les exclusions et les alertes.
hot signifie que la température de mai dépasse sa médiane passée d’au moins 1 °C.
single et multi désignent la zone centrale et la moyenne des trois zones sur les
mêmes dates. Deux conditions sur trois déclenchent une vigilance, entre hot,
un NDVI inférieur d’au moins 0,05 et un NDMI inférieur d’au moins 0,05.
Il faut deux mois de mai antérieurs ou plus. Les seuils restent exploratoires.

scores.csv donne les détections tp, fausses alertes fp et baisses manquées fn
sur n récoltes vérifiables. model_n et les scores de Brier concernent seulement
les probabilités des modèles de vigne. Les autres cultures n’ont pas de fichier
de rendement d’apprentissage daté à temps. folds.json détaille l’apprentissage
hors région avec les six rendements datés de chaque exemple au plus tard en N−2.

decisions.csv restitue les mesures des versions admissibles à l’échéance.
observations.json et sources.json contiennent aussi les versions ultérieures
pour l’audit. Les dates de version et de notice ne prouvent pas la première
diffusion. rotation.csv compare après coup les cultures déclarées N−2 et N,
hors modèle. Les masques RPG ne sont pas utilisés pour la vigilance.

Les GeoTIFF UTM de 20 m contiennent les deux indices par quinzaine de mai
dans l’ordre NDVI, NDMI. Multiplier les codes par 0,01 puis retrancher 1.
Le code 255 désigne les cellules invalides ou les versions indisponibles.
Les images sont arrondies après le calcul des mesures.
Sources Copernicus Sentinel modifié, Météo-France SYNOP, NOAA ISD,
RPG IGN / ASP, Douanes DGDDI et Agreste SAA. Détails dans sources.json
et observations.json. Les résultats restent des simulations historiques.
"""


def _tiff(source: ZipFile, zone: Data, y: Data, pos: int) -> bytes:
    grid = Affine(*zone["transform"])
    transform = Affine(grid.a * 2, 0, grid.c, 0, grid.e * 2, grid.f)
    with MemoryFile() as output:
        with output.open(
            driver="GTiff",
            width=SIDE,
            height=SIDE,
            count=4,
            dtype="uint8",
            nodata=255,
            compress="deflate",
            transform=transform,
            crs=f"EPSG:{zone['crs']}",
            interleave="band",
        ) as dst:
            dst.scales = (0.01,) * 4
            dst.offsets = (-1.0,) * 4
            for i, shot in enumerate(y["shots"]):
                pixels = (
                    fields._grid(source, shot["windows"][pos])
                    if shot["visible"]
                    else np.full((2, SIDE, SIDE), 255, dtype=np.uint8)
                )
                for k, band in enumerate(("NDVI", "NDMI")):
                    n = 2 * i + k + 1
                    dst.write(np.where(pixels[k] == 254, np.uint8(255), pixels[k]), n)
                    dst.set_band_description(n, band + " " + shot["date"])
                    dst.update_tags(
                        n,
                        as_of=y["as_of"],
                        available=shot["available"] or "",
                        scene_id=shot["scene_id"],
                        paired=shot["paired"],
                    )
        return bytes(output.read())


def bundle(crop: harvest.Crop) -> bytes:
    data = report(crop)
    out = BytesIO()
    with ZipFile(SNAPSHOT) as source, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for name, digest in data["files"].items():
            key = name if name in ("sources.json", "observations.json") else crop + "/" + name
            save(archive, name, fields._verified(source, key, digest))
        for f in (predictions, decisions, scores):
            save(archive, f.__name__ + ".csv", csv_table(f(data)))
        save(archive, "LIRE.txt", README.encode())
        for s in data["sites"]:
            for y in s["seasons"]:
                if any(shot["visible"] for shot in y["shots"]):
                    for pos, z in enumerate(s["zones"]):
                        save(
                            archive,
                            f"rasters/{s['code']}-{y['year']}-{pos}.tif",
                            _tiff(source, z, y, pos),
                        )
    return out.getvalue()
