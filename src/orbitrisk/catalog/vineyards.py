"""Read July station anomalies and paired images from the local vineyard archive."""

import hashlib
import json
from datetime import date
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Literal
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.catalog import coverage, fields, season
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.season_metrics import SIDE
from orbitrisk.catalog.signals import csv_table
from orbitrisk.catalog.spring import scores as spring_scores
from orbitrisk.timeseries import dated, forecast, spring
from orbitrisk.timeseries.vineyards import PANELS, SCOPES

SNAPSHOT = Path(__file__).with_name("vineyards.zip")
Data = dict[str, Any]
Scope = Literal["zone", "vineyard"]


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition du pilote viticole incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def visible(shot: Data, issue: str) -> bool:
    return bool(
        shot["visible"]
        and shot["date"]
        and dated.known(
            shot["available"], date.fromisoformat(shot["date"]), date.fromisoformat(issue)
        )
    )


def image(code: str, year: int, month: int, half: int, index: season.Index, scope: Scope) -> bytes:
    pair = next(
        (
            (r["imagery"], s)
            for site in report()["sites"]
            if site["code"] == code
            for r in site["seasons"]
            if r["year"] == year and r["imagery"]
            for m in r["imagery"]["months"]
            if m["month"] == month
            for s in m["shots"]
            if s["half"] == half and visible(s, r["as_of"])
        ),
        None,
    )
    if pair is None:
        raise KeyError("Image indisponible à cette date.")
    view, shot = pair
    with ZipFile(fields.SNAPSHOT) as z:
        raw = fields._grid(z, shot)[int(index == "ndmi")]
        if scope == "vineyard":
            raw = np.where(fields._mask(z, view), raw, np.uint8(255))
    return _png(view, fields._palette(index)[raw])


def _annual_mask(z: ZipFile, view: Data) -> NDArray[np.uint8]:
    return fields._mask(
        z,
        dict(
            mask_key=view["current_mask_key"],
            mask_sha256=view["current_sha256"],
            pixels=view["current_pixels"],
        ),
    )


def overlap(code: str, year: int) -> bytes:
    """Compare declarations after the harvest, independently of image availability."""
    view = next(
        (
            r["imagery"]
            for site in report()["sites"]
            if site["code"] == code
            for r in site["seasons"]
            if r["year"] == year
        ),
        None,
    )
    if not view:
        raise KeyError("Pas de masque de vigne pour ce site.")
    with ZipFile(fields.SNAPSHOT) as z:
        comparison = fields._mask(z, view) + 2 * _annual_mask(z, view)
    # Neither, 2018 only, selected year only, both.
    palette = np.array(
        [[0, 0, 0, 0], [193, 95, 36, 255], [71, 100, 187, 255], [8, 124, 105, 255]], dtype=np.uint8
    )
    return _png(view, palette[comparison])


def _png(view: Data, pixels: NDArray[np.uint8]) -> bytes:
    with MemoryFile() as out:
        with out.open(
            driver="PNG",
            width=SIDE,
            height=SIDE,
            count=4,
            dtype="uint8",
            transform=Affine(*view["transform"]),
        ) as dst:
            dst.write(pixels.transpose(2, 0, 1))
        return bytes(out.read())


def predictions(data: Data) -> list[Data]:
    rows = []
    for site in data["sites"]:
        for r in site["seasons"]:
            c = r["climate"]
            for panel, f in r["forecasts"].items():
                if panel == "vineyard" and not r["imagery"]:
                    continue
                row = {k: v for k, v in site.items() if k not in ("seasons", "code")}
                row.update(
                    {k: v for k, v in r.items() if k not in ("forecasts", "climate", "imagery")}
                )
                row.update(
                    panel=panel,
                    reference_years=" ".join(map(str, c["years"])),
                    climate_available=c["available"],
                    **{k: v for k, v in f.items() if k != "probabilities"},
                )
                for group, prefix in (("x", ""), ("reference", "reference_"), ("delta", "delta_")):
                    row.update({prefix + k: c[group].get(k) for k in spring.WEATHER})
                for k in ("frequency", *PANELS[panel]):
                    row["p_" + k] = (f["probabilities"] or {}).get(k)
                if panel == "vineyard":
                    view = r["imagery"]
                    row.update(
                        {k: view[k] for k in ("pixels", "current_pixels", "intersection_pixels")}
                    )
                    for scope in SCOPES:
                        for k in spring.MAY:
                            row[scope + "_" + k] = view["months"][-1][scope][k]
                            row[scope + "_" + k + "_slope"] = view[scope][k + "_slope"]
                rows.append(row)
    return rows


def observations(data: Data) -> list[Data]:
    rows = []
    for site in data["sites"]:
        for r in site["seasons"]:
            if not r["imagery"]:
                continue
            for m in r["imagery"]["months"]:
                for s in m["shots"]:
                    row = dict(
                        department=site["code"],
                        year=r["year"],
                        as_of=r["as_of"],
                        month=m["month"],
                        **{k: v for k, v in s.items() if k not in (*SCOPES, "key")},
                    )
                    for scope in SCOPES:
                        row.update({scope + "_" + k: v for k, v in s[scope].items()})
                        row.update({"mean_" + scope + "_" + k: v for k, v in m[scope].items()})
                    rows.append(row)
    return rows


def _tiff(z: ZipFile, row: Data) -> bytes:
    view = row["imagery"]
    with MemoryFile() as f:
        with f.open(
            driver="GTiff",
            width=SIDE,
            height=SIDE,
            count=14,
            dtype="uint8",
            nodata=255,
            compress="deflate",
            transform=Affine(*view["transform"]),
            crs=f"EPSG:{view['crs']}",
            interleave="band",
        ) as dst:
            dst.scales = (0.01,) * 12 + (1.0, 1.0)
            dst.offsets = (-1.0,) * 12 + (0.0, 0.0)
            for m in view["months"]:
                for shot in m["shots"]:
                    if visible(shot, row["as_of"]):
                        grids = fields._grid(z, shot)
                        pixels = np.where(grids == 254, np.uint8(255), grids)
                    else:
                        pixels = np.full((2, SIDE, SIDE), 255, dtype=np.uint8)
                    for i, k in enumerate(("NDVI", "NDMI")):
                        n = 4 * (m["month"] - 3) + 2 * (shot["half"] - 1) + i + 1
                        dst.write(pixels[i], n)
                        dst.set_band_description(n, k + " " + (shot["date"] or "absent"))
                        dst.update_tags(
                            n,
                            as_of=row["as_of"],
                            available=shot["available"] or "",
                            paired=shot["paired"],
                            scene_id=shot["scene_id"] or "",
                        )
            dst.write(fields._mask(z, view), 13)
            dst.set_band_description(13, "RPG VRC 2018 - retrospective")
            dst.write(_annual_mask(z, view), 14)
            dst.set_band_description(14, f"RPG VRC {row['year']} - audit only")
        return bytes(f.read())


README = """OrbitRisk · Vignes et écarts de printemps · Simulations au 1er juillet 2021–2025

Lire les codes départementaux, régionaux et de station comme du texte.
Les cases vides signalent les données absentes ou les abstentions.
Les colonnes p_ estiment la probabilité de perdre au moins 10 % de rendement
par hectare par rapport aux cinq récoltes précédentes. Alerte dès 50 %.
Une probabilité concerne le département entier, même sur les sites pilotes.

weather compare les mesures brutes de la station aux écarts à la médiane des
printemps précédents. La référence exige au moins trois printemps valides
parmi les cinq précédents, sans l’année courante. reference_years les détaille.
On compare la moyenne de mai et les cumuls de mars à mai pour la pluie, le gel,
le nombre de jours atteignant 25 °C et la plus longue série de jours chauds.

vineyard est une étude rétrospective distincte sur dix sites. La date de
version exacte des parcelles RPG de 2018 est inconnue. Le masque reste fixe.
Les deux modèles satellite ajoutent à la météo et aux écarts les indices
NDVI et NDMI de mai et leurs pentes de printemps par 30 jours. Comparer les
modèles sur les mêmes cas dans chaque groupe. Les régions cibles restent
hors apprentissage et le dernier rendement utilisé remonte au plus tard à N−2.
La fréquence de référence est recalculée dans chaque apprentissage.

Les scores de Brier mesurent l’erreur des probabilités. Plus le score est
faible, mieux c’est. Les colonnes tp, fp, fn désignent les baisses détectées,
les fausses alertes et les baisses manquées. Les bornes de gain retirent une
campagne évaluable à la fois sans réentraînement. Les observations et versions
tardives dans les fichiers JSON servent à l’audit des entraînements.

GeoTIFF à 20 m en projection UTM. Les bandes 1 à 12 alternent NDVI et NDMI
de la première quinzaine de mars à la seconde de mai. Appliquer code × 0,01 − 1
hors 255. Les éditions trop tardives sont masquées. La bande 13 vaut 1 sur
les cellules de vigne de 2018. La bande 14 indique les cellules déclarées
pendant la campagne étudiée, uniquement pour vérifier le recouvrement après
coup. Les valeurs sont calculées sur les réflectances avant arrondi des cartes.
Données Copernicus Sentinel modifiées, RPG IGN / ASP, Météo-France SYNOP,
NOAA ISD, Etalab et Douanes. Les résultats restent exploratoires.
"""


def bundle() -> bytes:
    data = report()
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(coverage.SNAPSHOT) as network,
        ZipFile(fields.SNAPSHOT) as images,
        ZipFile(out, "w") as archive,
    ):
        save(archive, "manifest.json", forecast._json(data))
        for key, digest in data["files"].items():
            source = network if key == "weather.json" else src
            save(archive, key, fields._verified(source, key, digest))
        for f in (predictions, observations, spring_scores):
            name = "scores" if f is spring_scores else f.__name__
            save(archive, name + ".csv", csv_table(f(data)))
        save(archive, "LIRE.txt", README.encode())
        for s in data["sites"]:
            for row in s["seasons"]:
                if row["imagery"]:
                    save(archive, f"rasters/{s['code']}-{row['year']}.tif", _tiff(images, row))
    return out.getvalue()
