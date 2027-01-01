"""Read the spring replays offline, serving only maps dated before July."""

import hashlib
import json
from collections.abc import Iterator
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
from orbitrisk.timeseries import dated, forecast
from orbitrisk.timeseries.spring import PANELS

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("spring.zip")


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read(crop + ".json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != crop:
        raise ValueError("Édition des prévisions de printemps incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def _visible(shot: Data, issue: str) -> bool:
    return bool(
        shot["visible"]
        and shot["date"]
        and dated.known(
            shot["available"], date.fromisoformat(shot["date"]), date.fromisoformat(issue)
        )
    )


def image(
    crop: harvest.Crop, code: str, year: int, month: int, half: int, index: season.Index
) -> bytes:
    shot = next(
        (
            shot
            for s in report(crop)["sites"]
            if s["code"] == code
            for y in s["seasons"]
            if y["year"] == year
            for m in y["months"]
            if m["month"] == month
            for shot in m["shots"]
            if shot["half"] == half and _visible(shot, y["as_of"])
        ),
        None,
    )
    if not shot:
        raise KeyError("Image non disponible à cette date.")
    with ZipFile(fields.SNAPSHOT) as archive:
        band = fields._grid(archive, shot)[int(index == "ndmi")]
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


def _records(data: Data) -> Iterator[tuple[Data, Data]]:
    for site in data["sites"]:
        for row in site["seasons"]:
            yield (
                dict(
                    crop=data["crop"],
                    department=site["code"],
                    name=site["name"],
                    region=site["region"],
                    year=row["year"],
                    as_of=row["as_of"],
                ),
                row,
            )


def predictions(data: Data) -> list[Data]:
    """One row per panel and target. Keep excluded cases alongside the predictions."""
    rows = []
    for base, r in _records(data):
        for panel, f in r["forecasts"].items():
            row = base | dict(
                panel=panel, train_n=f["train_n"], last_year=f["last_year"], reason=f["reason"]
            )
            row.update(
                {
                    k: r[k]
                    for k in (
                        "actual",
                        "change_pct",
                        "station",
                        "station_name",
                        "distance_km",
                        "available",
                        "rain_complete",
                        "rain_coverage_pct",
                        "rain_mm",
                        "frost_days",
                        "hot_days",
                        "hot_spell",
                        "ndvi_slope",
                        "ndmi_slope",
                    )
                }
            )
            row.update({k: r["months"][-1][k] for k in ("temp_c", "ndvi", "ndmi")})
            for name in ("frequency", *PANELS[panel]):
                row["p_" + name] = (f["probabilities"] or {}).get(name)
            rows.append(row)
    return rows


def observations(data: Data) -> list[Data]:
    rows = []
    for base, r in _records(data):
        for m in r["months"]:
            monthly = {
                ("monthly_" + k if k in ("ndvi", "ndmi") else k): v
                for k, v in m.items()
                if k != "shots"
            }
            for shot in m["shots"]:
                rows.append(base | monthly | {k: v for k, v in shot.items() if k != "key"})
    return rows


def scores(data: Data) -> list[Data]:
    rows = []
    for scope, panels in ({"all": data["summary"]} | data["annual"]).items():
        for panel, stats in panels.items():
            for method, score in stats["methods"].items():
                lo, hi = score["gain_range"] or (None, None)
                rows.append(
                    dict(
                        crop=data["crop"],
                        year=scope,
                        panel=panel,
                        method=method,
                        **{k: stats[k] for k in ("total", "predicted", "n", "positives")},
                        **{k: v for k, v in score.items() if k != "gain_range"},
                        gain_min=lo,
                        gain_max=hi,
                    )
                )
    return rows


def _tiff(source: ZipFile, site: Data, y: Data) -> bytes:
    with MemoryFile() as output:
        with output.open(
            driver="GTiff",
            width=SIDE,
            height=SIDE,
            count=12,
            dtype="uint8",
            nodata=255,
            compress="deflate",
            transform=Affine(*site["transform"]),
            crs=f"EPSG:{site['crs']}",
            interleave="band",
        ) as dst:
            dst.scales = (0.01,) * 12
            dst.offsets = (-1.0,) * 12
            for m in y["months"]:
                for s in m["shots"]:
                    if _visible(s, y["as_of"]):
                        values = fields._grid(source, s)
                        pixels = np.where(values == 254, np.uint8(255), values)
                    else:
                        pixels = np.full((2, SIDE, SIDE), 255, dtype=np.uint8)
                    for i, k in enumerate(("NDVI", "NDMI")):
                        n = (m["month"] - 3) * 4 + (s["half"] - 1) * 2 + i + 1
                        dst.write(pixels[i], n)
                        dst.set_band_description(n, k + " " + (s["date"] or "absent"))
                        dst.update_tags(
                            n,
                            as_of=y["as_of"],
                            available=s["available"] or "",
                            scene_id=s["scene_id"] or "",
                            usable=s["usable"],
                        )
        return bytes(output.read())


def strict_report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        content = fields._verified(
            z, "wine/complete_rain.json", report("wine")["files"]["complete_rain.json"]
        )
    data: Data = json.loads(content)
    return data | dict(crop="wine")


README = """OrbitRisk · Printemps · Simulation au 1er juillet, de 2022 à 2025

Lire les codes départementaux comme du texte. Une case vide indique une
donnée manquante ou une abstention. Seule la vigne dispose de rendements
historiques suffisamment datés pour un entraînement. Les résultats des autres
cultures sont des observations après coup.

predictions.csv donne les probabilités p_ avec la température moyenne de mai,
la pluie mesurée, les jours de gel, les jours atteignant 25 °C et la longueur
de la plus longue série de ces jours de mars à mai. L’observation des températures
est espacée de trois heures. La pluie couvre au moins 98 % des intervalles
de chaque mois, jusqu’au 31 mai à 21 h UTC, sans estimation des lacunes.
Les indices de mai et leurs pentes sur 30 jours portent sur un carré central
de 2,56 km de côté. La pente exige mai et au moins un autre mois de printemps.
Les dates moyennes des scènes exploitables déterminent l’espacement des mois.

Comparer les scores dans un seul groupe à la fois (panel). Le groupe weather
n’exige aucune image. Le groupe satellite réentraîne tous ses modèles sur
les mêmes cas disposant aussi d’une trajectoire. Les colonnes tp, fp et fn
désignent les baisses détectées, les fausses alertes et les baisses manquées
au seuil de 50 %. Une baisse correspond à au moins 10 % de rendement en moins
par hectare comparé aux cinq récoltes antérieures. Le gain soustrait l’erreur
de Brier du modèle à celle de la fréquence historique, à effectif constant.
gain_min et gain_max retirent une campagne évaluable à la fois sans réentraînement.
La variante complete_rain exige des mesures de pluie sans intervalle manquant
en réentraînant tous les modèles. Elle concerne uniquement la vigne.

observations.csv et les GeoTIFF décrivent les dates de mars à mai par quinzaine.
Les bandes à 20 m alternent NDVI et NDMI. Appliquer code × 0,01 − 1 hors 255.
Les cellules claires sont conservées même sur une image trop peu couverte.
Les statistiques précèdent l’arrondi de la carte. Une version trop tardive est
masquée dans le GeoTIFF. observations.json et sources.json conservent aussi les
versions ultérieures pour l’audit de chaque entraînement décrit dans folds.json.
Données Copernicus Sentinel modifiées 2018–2025, Météo-France SYNOP, NOAA ISD,
Douanes et Agreste SAA. Ce bilan historique ne constitue pas un service d’alerte.
"""


def bundle(crop: harvest.Crop) -> bytes:
    data = report(crop)
    out = BytesIO()
    with ZipFile(SNAPSHOT) as z, ZipFile(fields.SNAPSHOT) as source, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for name, digest in data["files"].items():
            key = name if name in ("sources.json", "observations.json") else crop + "/" + name
            save(archive, name, fields._verified(z, key, digest))
        for f in (predictions, observations, scores):
            save(archive, f.__name__ + ".csv", csv_table(f(data)))
        if crop == "wine":
            alt = strict_report()
            for f in (predictions, scores):
                save(archive, "complete_rain_" + f.__name__ + ".csv", csv_table(f(alt)))
        save(archive, "LIRE.txt", README.encode())
        for s in data["sites"]:
            for y in s["seasons"]:
                if any(_visible(o, y["as_of"]) for m in y["months"] for o in m["shots"]):
                    save(archive, f"rasters/{s['code']}-{y['year']}.tif", _tiff(source, s, y))
    return out.getvalue()
