"""Offline access to date-specific vineyard forecasts, monthly measurements and audit."""

import hashlib
import json
from datetime import date
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.catalog import fields, season, vineyards
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.season_metrics import SIDE
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import dated, forecast, vine_timing

SNAPSHOT = Path(__file__).with_name("wine_calendar.zip")
Data = dict[str, Any]


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition des échéances incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def _pixels(z: ZipFile, shot: Data) -> NDArray[np.uint8]:
    raw = fields._verified(z, shot["key"], shot["sha256"])
    grid = np.frombuffer(raw, dtype=np.uint8).reshape(2, SIDE, SIDE)
    if (
        np.any((grid > 200) & (grid < 254))
        or not np.array_equal(grid[0] >= 254, grid[1] >= 254)
        or not np.array_equal(grid[0] == 255, grid[1] == 255)
    ):
        raise ValueError("Pixels de vigne incohérents.")
    return grid


def image(code: str, year: int, horizon: int, month: int, index: season.Index) -> bytes:
    preview = next(
        (
            m
            for site in report()["sites"]
            if site["code"] == code
            for r in site["seasons"]
            if r["year"] == year
            for i in r["issues"]
            if i["horizon"] == horizon and i["imagery"]
            for m in i["imagery"]["months"]
            if m["month"] == month and m["shots"]
        ),
        None,
    )
    if (
        not preview
        or month > horizon - 2
        or not dated.known(
            preview["available"], date.fromisoformat(preview["date"]), date(year, horizon, 1)
        )
    ):
        raise KeyError("Image absente à cette date.")
    with ZipFile(SNAPSHOT) as z:
        pixels = _pixels(z, preview)[int(index == "ndmi")]
    return vineyards._png(preview, fields._palette(index)[pixels])


def predictions(data: Data) -> list[Data]:
    rows = []
    for site in data["sites"]:
        base = {k: site[k] for k in ("name", "region", "station", "station_name", "distance_km")}
        for r in site["seasons"]:
            for panel, models in vine_timing.PANELS.items():
                if panel == "satellite" and not site["vineyard"]:
                    continue
                common = r["actual"] is not None and all(
                    i[panel]["probabilities"] for i in r["issues"]
                )
                for i in r["issues"]:
                    f = i[panel]
                    row = dict(
                        department=site["code"],
                        year=r["year"],
                        panel=panel,
                        horizon=i["horizon"],
                        as_of=i["as_of"],
                        common=common,
                        **base,
                        **{
                            k: i[k]
                            for k in ("available", "area_ha", "area_year", "rain_coverage_pct")
                        },
                        **(i["features"] or {}),
                        **{k: f[k] for k in ("reason", "train_n", "last_year")},
                        **{"p_" + k: (f["probabilities"] or {}).get(k) for k in models},
                        actual=r["actual"],
                        change_pct=r["change_pct"],
                    )
                    if panel == "satellite":
                        v = i["imagery"]
                        row.update({k: v[k] for k in ("mask_year", "windows", "parcels", "pixels")})
                        row.update({k: v["months"][-1][k] for k in dated.INDICES})
                    rows.append(row)
    return rows


def scores(data: Data) -> list[Data]:
    rows = []
    for panel, series in (data["summary"] | {"fixed_training": data["fixed_training"]}).items():
        for r in series:
            for scope in ("all", "common"):
                stats = r[scope]
                for method, measure in stats["methods"].items():
                    main = scope == "common" and method == (
                        "vines" if panel == "satellite" else "weather"
                    )
                    rows.append(
                        dict(
                            panel=panel,
                            scope=scope,
                            horizon=r["horizon"],
                            method=method,
                            **{k: v for k, v in stats.items() if k != "methods"},
                            **measure,
                            first_tp=r["first_tp"] if main else None,
                            first_fp=r["first_fp"] if main else None,
                        )
                    )
    return rows


def overlap(data: Data) -> list[Data]:
    return [
        dict(
            department=r["department"],
            year=r["year"],
            mask_year=2018 if k == "fixed" else r["year"] - 2,
            scope=k,
            **r[k],
        )
        for r in data["overlap"]
        for k in ("fixed", "lagged")
    ]


def matched(data: Data) -> list[Data]:
    return [
        {k: v for k, v in r.items() if k != "probabilities"}
        | {"p_" + k: v for k, v in (r["probabilities"] or {}).items()}
        for r in data["matched"]
    ]


def months(data: Data) -> list[Data]:
    return [
        dict(
            department=s["code"],
            year=r["year"],
            as_of=i["as_of"],
            mask_year=i["imagery"]["mask_year"],
            **{k: v for k, v in m.items() if k not in ("transform", "key", "sha256")},
        )
        for s in data["sites"]
        if s["vineyard"]
        for r in s["seasons"]
        for i in r["issues"]
        for m in i["imagery"]["months"]
    ]


def _layer(land: Data) -> bytes:
    features = []
    for r in land.values():
        for w in r["windows"]:
            props = {k: w[k] for k in ("position", "parcels", "pixels", "dx", "dy")}
            props.update({k: r[k] for k in ("department", "year", "mask_year")})
            props.update(ha=w["pixels"] * 0.04)
            features.append(
                dict(
                    type="Feature",
                    id=w["mask_key"],
                    properties=props,
                    geometry=dict(type="Point", coordinates=[w["lon"], w["lat"]]),
                )
            )
    return forecast._json(dict(type="FeatureCollection", features=features))


def _tiff(z: ZipFile, w: Data, year: int) -> bytes:
    """Archive each window once. Only images issued before August are readable."""
    cutoff = date(year, 8, 1)
    mask = fields._mask(z, w)
    shots = {(s["month"], s["half"]): s for s in w["shots"]}
    with MemoryFile() as f:
        with f.open(
            driver="GTiff",
            width=SIDE,
            height=SIDE,
            count=17,
            dtype="uint8",
            nodata=255,
            compress="deflate",
            transform=Affine(*w["transform"]),
            crs=f"EPSG:{w['crs']}",
            interleave="band",
        ) as dst:
            dst.scales = (0.01,) * 16 + (1.0,)
            dst.offsets = (-1.0,) * 16 + (0.0,)
            for m in range(3, 7):
                for h in (1, 2):
                    s = shots.get((m, h))
                    bands = np.full((2, SIDE, SIDE), 255, dtype=np.uint8)
                    if s and dated.known(s["available"], date.fromisoformat(s["date"]), cutoff):
                        raw = _pixels(z, s)
                        if not np.array_equal(raw[0] != 255, mask):
                            raise ValueError("Masque de vigne incompatible avec les images.")
                        if s["status"] == "ok":
                            bands = np.where(raw == 254, np.uint8(255), raw)
                    for j, k in enumerate(("NDVI", "NDMI")):
                        n = 4 * (m - 3) + 2 * (h - 1) + j + 1
                        dst.write(bands[j], n)
                        dst.set_band_description(n, f"{k} {year}-{m:02d} Q{h}")
                        if s:
                            dst.update_tags(
                                n,
                                available=s["available"],
                                acquired=s["date"],
                                scene_id=s["scene_id"],
                                status=s["status"],
                            )
            dst.write(mask, 17)
            dst.set_band_description(17, f"RPG VRC {year - vine_timing.LAG}")
        return bytes(f.read())


README = """OrbitRisk · Échéances viticoles du 1er mai au 1er août, campagnes 2021–2025

Lire les codes départementaux et les stations comme du texte. Les cases vides
signalent une absence de données ou de prévision. Chaque risque p_ concerne
une baisse de rendement départemental par hectare d’au moins 10 % par rapport
à la moyenne des cinq récoltes précédentes. Alerte dès 50 %. La région évaluée
reste hors apprentissage. Un exemple d’apprentissage exige six rendements
publiés et une campagne remontant au plus tard à N−2.

predictions.csv distingue les prévisions météo des essais rétrospectifs sur
les déclarations de vigne de N−2. Le modèle météo est réentraîné sur les
mêmes exemples que le modèle enrichi p_vines dans le groupe satellite.
Les versions historiques du registre RPG restent incertaines. Date limite
de mesure en fin de mois M−2. Une édition doit précéder le premier du mois M.

scores.csv donne les résultats par échéance sur tous les cas et sur les
récoltes vérifiables communes aux quatre dates. Brier faible = moindre erreur.
tp, fp et fn désignent détections, fausses alertes et baisses manquées.
first_tp et first_fp ne comptent que les nouvelles alertes sur les cas communs.
fixed_training réestime rétrospectivement la météo avec les mêmes récoltes
d’apprentissage aux quatre dates. Ce contrôle ne sert à aucune décision.

months.csv donne les moyennes NDVI et NDMI sur les couples fenêtre et date
retenus à chaque échéance. Chaque couple a le même poids. date et position
désignent la vignette illustrative. Le calcul utilise les indices du dernier
mois et, à partir de juin, leurs moyennes sur les mois disponibles depuis mars.
La trajectoire des indices ne prouve aucun stade de développement précis.

matched.csv compare les deux découpages sur les mêmes images centrales,
récoltes et apprentissages. fixed utilise 2018 et lagged la campagne N−2.
overlap.csv confronte chaque découpage aux déclarations finales des dix sites
centraux, après les prévisions. La ligne all additionne les cellules avant
de calculer les rapports. Le rappel mesure la part des déclarations annuelles
retrouvées. La précision donne la part du masque confirmée à la fin.

windows.geojson localise les 90 centres pour les huit années 2018–2025.
La position 0 désigne le centre initial et 1 ou 2 un voisin. Le décompte
de parcelles porte sur les intérieurs à 10 m. Les cellules de 20 m en
retiennent quatre à la fois. Ne pas additionner les campagnes.
GeoTIFF en UTM à 20 m pour les fenêtres admissibles du test. Bandes 1 à 16
par quinzaine dès mars, alternant NDVI et NDMI. Appliquer code × 0,01 − 1
hors 255. Bande 17 binaire pour le RPG. Cartes arrêtées au 1er août.
Pour une échéance plus précoce, filtrer aussi sur le mois et la date
de disponibilité. Les fichiers JSON documentent les observations originales,
les éditions et les apprentissages, y compris les versions trop tardives.

Données Copernicus Sentinel modifiées, RPG IGN / ASP, Météo-France SYNOP,
NOAA ISD, Etalab et Douanes. Les simulations restent exploratoires.
"""


def bundle() -> bytes:
    data = report()
    out = BytesIO()
    with ZipFile(SNAPSHOT) as src, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for key, digest in data["files"].items():
            save(archive, key, fields._verified(src, key, digest))
        for f in (predictions, months, scores, overlap, matched):
            save(archive, f.__name__ + ".csv", csv_table(f(data)))
        save(archive, "LIRE.txt", README.encode())
        land = json.loads(src.read("observations.json"))
        save(archive, "windows.geojson", _layer(land))
        for key, r in land.items():
            if r["year"] in data["years"]:
                for w in r["windows"]:
                    if w["shots"]:
                        save(
                            archive, f"rasters/{key}-{w['position']}.tif", _tiff(src, w, r["year"])
                        )
    return out.getvalue()
