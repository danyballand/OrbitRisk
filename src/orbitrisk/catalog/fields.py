"""Read paired Sentinel-2 measurements, preview either footprint and export the source grids."""

import hashlib
import json
from collections.abc import Iterator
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

from orbitrisk.catalog import harvest, season
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.season_metrics import SIDE
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast

SNAPSHOT = Path(__file__).with_name("fields.zip")
Scope = Literal["zone", "crop"]
Data = dict[str, Any]


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as source:
        body = source.read(f"{crop}.json")
    data: Data = json.loads(body)
    if data["crop"] != crop or data["schema"] != 1:
        raise ValueError("Édition des observations par culture incompatible.")
    return data | {"version": hashlib.sha256(body).hexdigest()}


def _verified(source: ZipFile, key: str, digest: str) -> bytes:
    raw = source.read(key)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Fichier d’audit modifié {key}.")
    return raw


def _mask(source: ZipFile, year: Data) -> NDArray[np.uint8]:
    raw = _verified(source, year["mask_key"], year["mask_sha256"])
    mask = np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape(SIDE, SIDE)
    if int(mask.sum()) != year["pixels"]:
        raise ValueError("Surface du masque RPG incohérente.")
    return mask


def _grid(source: ZipFile, shot: Data) -> NDArray[np.uint8]:
    raw = _verified(source, shot["key"], shot["sha256"])
    grid = np.frombuffer(raw, dtype=np.uint8).reshape(2, SIDE, SIDE)
    if np.any((grid > 200) & (grid != 254)) or not np.array_equal(grid[0] == 254, grid[1] == 254):
        raise ValueError("Indices de la fenêtre Sentinel-2 incompatibles.")
    return grid


@lru_cache(maxsize=2)
def _palette(index: season.Index) -> NDArray[np.uint8]:
    """Use exactly the same colours as Saison in both previews."""
    stops = season.LEGENDS[index]
    points = [p["value"] for p in stops]
    colors = np.array([list(bytes.fromhex(str(p["color"])[1:])) for p in stops])
    lut = np.full((256, 4), 255, dtype=np.uint8)
    for channel, values in enumerate(colors.T):
        lut[:, channel] = np.interp(np.arange(256) / 100 - 1, points, values).round()
    lut[254, :3] = [165, 177, 189]
    lut[255, 3] = 0
    return lut


def image(
    crop: harvest.Crop,
    code: str,
    year: int,
    month: int,
    half: int,
    index: season.Index,
    scope: Scope,
) -> bytes:
    pair = next(
        (
            (campaign, shot)
            for site in report(crop)["sites"]
            if site["code"] == code
            for campaign in site["seasons"]
            if campaign["year"] == year
            for record in campaign["months"]
            if record["month"] == month
            for shot in record["shots"]
            if shot["half"] == half and shot["scene_id"]
        ),
        None,
    )
    if pair is None:
        raise KeyError("Aucune acquisition à cette date.")
    campaign, shot = pair
    with ZipFile(SNAPSHOT) as source:
        raster = _grid(source, shot)[int(index == "ndmi")]
        if scope == "crop":
            raster = np.where(_mask(source, campaign), raster, np.uint8(255))
    with MemoryFile() as output:
        with output.open(
            driver="PNG",
            width=SIDE,
            height=SIDE,
            count=4,
            dtype="uint8",
            transform=Affine(*campaign["transform"]),
        ) as dst:
            dst.write(_palette(index)[raster].transpose(2, 0, 1))
        return bytes(output.read())


def _geotiff(source: ZipFile, campaign: Data) -> bytes:
    """One stack per site-year with a fixed pair of bands per slot and the exact annual mask."""
    slots = [(m["month"], s) for m in campaign["months"] for s in m["shots"]]
    if [(m, s["half"]) for m, s in slots] != [(m, h) for m in range(3, 7) for h in (1, 2)]:
        raise ValueError("Calendrier des acquisitions Sentinel-2 incomplet.")
    total = 2 * len(slots) + 1
    with MemoryFile() as buf:
        with buf.open(
            driver="GTiff",
            width=SIDE,
            height=SIDE,
            count=total,
            dtype="uint8",
            transform=Affine(*campaign["transform"]),
            crs=f"EPSG:{campaign['crs']}",
            nodata=255,
            compress="deflate",
            interleave="band",
        ) as dst:
            dst.scales = (0.01,) * (total - 1) + (1.0,)
            dst.offsets = (-1.0,) * (total - 1) + (0.0,)
            mask = _mask(source, campaign)
            for i, (month, shot) in enumerate(slots):
                if shot["scene_id"]:
                    grid = _grid(source, shot)
                else:
                    grid = np.full((2, SIDE, SIDE), 255, dtype=np.uint8)
                for k, band in enumerate(("NDVI", "NDMI")):
                    pos = i * 2 + k + 1
                    dst.write(np.where(grid[k] == 254, np.uint8(255), grid[k]), pos)
                    dst.set_band_description(pos, f"{band} {shot['date'] or 'absent'}")
                    dst.update_tags(
                        pos,
                        month=month,
                        half=shot["half"],
                        scene_id=shot["scene_id"] or "",
                        zone_status=shot["zone"]["status"],
                        crop_status=shot["crop"]["status"],
                        paired=shot["paired"],
                    )
            dst.write(mask, total)
            dst.set_band_description(total, "RPG")
        return bytes(buf.read())


def _records(data: Data) -> Iterator[tuple[Data, Data]]:
    for site in data["sites"]:
        for campaign in site["seasons"]:
            for row in campaign["months"]:
                yield (
                    dict(
                        crop=data["crop"],
                        department=site["code"],
                        name=site["name"],
                        region=site["region"],
                        region_name=data["regions"][site["region"]],
                        year=campaign["year"],
                        observed_month=row["month"],
                        forecast_month=row["month"] + 2,
                        parcels=campaign["parcels"],
                        pixels=campaign["pixels"],
                    ),
                    row,
                )


def _indices(row: Data) -> Data:
    return {
        f"{scope}_{name}": value for scope in ("zone", "crop") for name, value in row[scope].items()
    }


def observations(data: Data) -> list[Data]:
    return [
        attrs | {k: v for k, v in shot.items() if k not in ("zone", "crop")} | _indices(shot)
        for attrs, row in _records(data)
        for shot in row["shots"]
    ]


def months(data: Data) -> list[Data]:
    return [
        attrs | dict(count=row["count"], reason=row["reason"]) | _indices(row)
        for attrs, row in _records(data)
    ]


def predictions(data: Data) -> list[Data]:
    """Keep missing forecasts and negative predictions distinguishable even for sparse crops."""
    rows = []
    names = sorted({key for keys in data["methods"].values() for key in keys})
    for attrs, month in _records(data):
        observation = month["forecast"] or {}
        row = dict(attrs, reason=month["reason"], count=month["count"])
        for name in (
            "as_of",
            "observed_through",
            "actual",
            "change_pct",
            "frequency",
            "train_n",
            "last_year",
        ):
            row[name] = observation.get(name)
        row.update({f"x_{k}": observation.get("x", {}).get(k) for k in names})
        for method in data["methods"]:
            probability = observation["predictions"][method] if observation else None
            row[f"p_{method}"] = probability
            row[f"alert_{method}"] = None if probability is None else probability >= 0.5
        rows.append(row)
    return rows


def scores(data: Data) -> list[Data]:
    rows = []
    for summary in data["summary"]:
        for scope, groups in (
            ("paired", {"all": summary["scores"]}),
            ("annual", summary["annual"]),
            ("without_year", summary["without_year"]),
            ("regional", summary["regional"]),
        ):
            for key, stats in groups.items():
                region = key if scope == "regional" else "all"
                for method, metrics in stats["methods"].items():
                    rows.append(
                        dict(
                            crop=data["crop"],
                            scope=scope,
                            month=summary["month"],
                            region=region,
                            region_name=data["regions"].get(region, ""),
                            year=key if scope in ("annual", "without_year") else "all",
                            n=stats["n"],
                            positives=stats["positives"],
                            frequency_brier=stats["frequency_brier"],
                            gain=stats["gain"],
                            method=method,
                            **metrics,
                        )
                    )
    return rows


README = """Sentinel-2 et parcelles déclarées au RPG, de mars à juin 2018–2025.
Lire les codes géographiques comme du texte. Une cellule vide signifie
qu’une valeur est indisponible. Les probabilités sont des fractions.

observations.csv détaille les deux créneaux mensuels (jours 1–15 puis 16–fin).
zone_ décrit le carré entier de 2,56 km de côté. crop_ se limite aux cellules
intérieures de la culture déclarée cette année. La scène et les indicateurs
de validité des pixels sont communs. Les mesures d’une paire doivent être
exploitables des deux côtés pour être retenues (paired). Il faut au moins
25 cellules claires et 60 % de couverture sur chaque emprise.

months.csv donne les moyennes des paires retenues, à poids égal par date.
count est leur nombre. Une scène absente, sans culture ou insuffisamment
couverte ne fournit pas de paire. Les indices sont calculés avant arrondi.

predictions.csv indique les probabilités p_ et les alertes alert_ au seuil
de 50 %. Les colonnes x_ contiennent les variables utilisées pour
chaque prévision. À chaque mois observé (observed_month) correspond une date simulée
au premier jour du mois M+2 (forecast_month). reason signale les prévisions
absentes. actual vaut 1 si le rendement départemental baisse d’au moins
10 % par rapport à la moyenne des cinq campagnes précédentes. Les modèles
excluent la région évaluée et utilisent les récoltes jusqu’en N−2.

scores.csv compare, pour les mêmes récoltes et dates, la météo (weather)
et l’ajout de MODIS départemental (modis), de Sentinel-2 sur toute la
fenêtre (zone) ou sur la culture (crop). Le Brier est une erreur quadratique
moyenne, plus faible si les probabilités sont meilleures. frequency_brier
est le Brier de la fréquence historique. gain est le Brier zone moins le
Brier crop, positif si le masque améliore le score. Les bilans portent sur
tous les cas (paired), sur une campagne (annual), sur une région (regional)
ou sur toutes les campagnes sauf celle indiquée (without_year).

Les GeoTIFF UTM de 20 m contiennent toute la fenêtre. Les bandes 1 à 16
alternent NDVI et NDMI par quinzaine, à partir de mars. La valeur physique
vaut le code brut × 0,01 − 1. Le code 255 indique un pixel invalide ou
une date sans image. La bande 17 vaut 1 sur la culture et 0 ailleurs.
Les cellules claires sont conservées même pour les créneaux écartés.

manifest.json décrit le pilote. Voir sources.json pour la provenance et
folds.json pour les entraînements. Ces simulations exploratoires utilisent
des masques RPG connus rétrospectivement. Elles concernent des rendements
départementaux. La fiabilité sur une campagne future reste à établir.
Données Copernicus Sentinel modifiées (2018–2025) et RPG IGN / ASP.
"""


def bundle(crop: harvest.Crop) -> bytes:
    data = report(crop)
    out = BytesIO()
    with Env(), ZipFile(SNAPSHOT) as source, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for name, digest in data["files"].items():
            save(archive, name, _verified(source, f"{crop}/{name}", digest))
        for site in data["sites"]:
            for campaign in site["seasons"]:
                filename = f"rasters/{site['code']}-{campaign['year']}.tif"
                save(archive, filename, _geotiff(source, campaign))
        for name, rows in (
            ("observations", observations(data)),
            ("months", months(data)),
            ("predictions", predictions(data)),
            ("scores", scores(data)),
        ):
            save(archive, name + ".csv", csv_table(rows))
        save(archive, "LIRE.txt", (README + "\n" + data["note"] + "\n").encode())
    return out.getvalue()
