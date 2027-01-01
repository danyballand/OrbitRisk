"""Publish the continental comparison in the local observatory and GIS downloads."""

import csv
import hashlib
from functools import lru_cache
from io import BytesIO, StringIO
from typing import Any
from zipfile import ZipFile

import numpy as np
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from orbitrisk.catalog import earth_grid, earth_reference
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import climate_shift, earth_shift
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
SOURCE = "CRU TS v4.10 · Climatic Research Unit, University of East Anglia"
PROFILES = climate_shift.PROFILES


def _rolling(grid: Data, key: str, valid: list[int]) -> list[list[float]]:
    yearly = grid[key].astype(np.float64).reshape(len(grid["years"]), -1)[:, valid]
    series = np.lib.stride_tricks.sliding_window_view(yearly, climate_shift.SPAN, axis=0)
    return series.mean(axis=-1).T.round(3).tolist()  # type: ignore[no-any-return]


def _results(
    analysis: Data, valid: list[int], temp: list[list[float]], rain: list[list[float]]
) -> Data:
    zones = analysis["zones"]
    membership = {i: z["id"] for z in zones for i in z["cells"]}
    scores = analysis["windows"].reshape(len(analysis["windows"]), -1)[:, valid]
    if not np.isfinite(scores).all():
        raise ValueError("Séries climatiques incomplètes sur la surface retenue.")
    keys = ("slope", "change50", "change90", "low", "high")
    cells = [
        dict(
            id=i,
            temp=temp[n],
            rain=rain[n],
            windows=row,
            status=int(analysis["status"].flat[i]),
            zone=membership.get(i),
            **{k: round(float(analysis[k].flat[i]), 5) for k in keys},
        )
        for n, (i, row) in enumerate(zip(valid, scores.T.round(4).tolist(), strict=True))
    ]
    return dict(cells=cells, zones=zones, summary=analysis["summary"])


@lru_cache(maxsize=1)
def report() -> Data:
    grid = earth_grid.load()
    analyses = {k: earth_shift.analyze(grid, k) for k in PROFILES}
    names, checks = earth_reference.comparison(grid, {k: v["change"] for k, v in analyses.items()})
    area, land = grid["area"], grid["land"]
    rows, cols = area.shape
    valid = np.flatnonzero(area > 0).tolist()
    excluded = np.flatnonzero((land > 0) & (area == 0)).tolist()
    cells = [
        dict(
            id=i,
            lat=float(grid["lat"][i // cols]),
            lon=float(grid["lon"][i % cols]),
            name=names.get(str(i), "Littoral et îles"),
            area=round(float(area.flat[i]), 4),
            quality=round(100 * float(area.flat[i] / land.flat[i]), 3),
        )
        for i in valid
    ]
    observations = {k: _rolling(grid, k, valid) for k in ("short", "long", "rain")}
    results = {
        key: _results(analyses[key], valid, observations[p["season"]], observations["rain"])
        for key, p in PROFILES.items()
    }
    data = dict(
        schema=1,
        source=SOURCE,
        years=grid["years"],
        grid=dict(step=2, rows=rows, cols=cols),
        profiles=PROFILES,
        cells=cells,
        excluded=excluded,
        results=results,
        checks=checks,
        provenance=grid["meta"],
        threshold=earth_shift.THRESHOLD,
        weights=list(earth_shift.WEIGHTS),
    )
    return data | dict(version=hashlib.sha256(_json(data)).hexdigest())


def _tables(data: Data, grid: Data) -> dict[str, bytes]:
    zones, checks, features = [], [], []
    for key, result in data["results"].items():
        for z in result["zones"]:
            zones.append(dict(profile=key, **(z | {"cells": len(z["cells"])})))
        for kind in ("regions", "points"):
            for row in data["checks"][kind]:
                scores = row["scores"][key] if row["scores"] else {}
                checks.append(
                    dict(
                        profile=key,
                        kind=kind,
                        name=row["name"],
                        cell=row["cell"],
                        coverage=row["coverage"],
                        **scores,
                    )
                )
    # One polygon per domain cell, including excluded land. The mask gives exact support.
    by_id = {c["id"]: (n, c) for n, c in enumerate(data["cells"])}
    for i in sorted([*by_id, *data["excluded"]]):
        row, col = divmod(i, 180)
        x, y = col * 2 - 180, 90 - row * 2
        props = dict(id=i, land_km2=round(float(grid["land"].flat[i]), 4), area=0.0, quality=0.0)
        if i in by_id:
            n, c = by_id[i]
            props.update(c)
            for key, result in data["results"].items():
                s = result["cells"][n]
                for field in ("status", "zone", "slope", "low", "high"):
                    props[key + "_" + field] = s[field]
                props[key + "_change"] = round(s["windows"][-1] - s["windows"][0], 4)
        ring = [[x, y], [x, y - 2], [x + 2, y - 2], [x + 2, y], [x, y]]
        features.append(
            dict(
                type="Feature", properties=props, geometry=dict(type="Polygon", coordinates=[ring])
            )
        )
    return {
        "zones.csv": csv_table(zones),
        "checks.csv": csv_table(checks),
        "cells.geojson": _json(dict(type="FeatureCollection", features=features)),
    }


def _annual(grid: Data, ids: list[int]) -> bytes:
    out = StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["id", "year", "temp_long", "temp_short", "rain"])
    for n, year in enumerate(grid["years"]):
        t, s, r = (grid[k][n].ravel() for k in ("long", "short", "rain"))
        writer.writerows((i, year, t[i], s[i], r[i]) for i in ids)
    return out.getvalue().encode()


def _raster(bands: dict[str, Any], step: float) -> bytes:
    with MemoryFile() as mem:
        with mem.open(
            driver="GTiff",
            width=int(360 / step),
            height=int(180 / step),
            count=len(bands),
            dtype="float32",
            nodata=-9999,
            crs="EPSG:4326",
            transform=from_origin(-180, 90, step, step),
            compress="deflate",
        ) as ds:
            for n, (name, values) in enumerate(bands.items(), 1):
                ds.write(values.astype("float32"), n)
                ds.set_band_description(n, name)
        return bytes(mem.read())


def _profiles(data: Data) -> dict[str, bytes]:
    ids = [c["id"] for c in data["cells"]]
    result = {}
    for key, profile in data["results"].items():
        rows = profile["cells"]
        stats = {k: [r[k] for r in rows] for k in ("slope", "status", "low", "high")}
        for year in (1991, 2015, 2025):
            stats["score_" + str(year)] = [r["windows"][year - 1991] for r in rows]
        bands = {}
        for name, values in stats.items():
            arr = np.full((90, 180), -9999, dtype=np.float32)
            arr.flat[ids] = values
            bands[name] = arr
        result[key + ".tif"] = _raster(bands, 2)
    return result


README = """OrbitRisk · Évolution de la compatibilité climatique · 1982–2025

CRU-TS v4.10 · Climatic Research Unit, University of East Anglia
https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/
Harris et al. (2020) https://doi.org/10.1038/s41597-020-0453-3
Base dérivée CRU-TS sous ODbL 1.0, contenus sous DBCL 1.0
https://opendatacommons.org/licenses/odbl/1-0/
https://opendatacommons.org/licenses/dbcl/1-0/
Contrôles par TerraClimate v1.1 (Abatzoglou et coll., CC BY 4.0,
https://doi.org/10.5281/zenodo.23961197) et NASA POWER · MERRA-2.
Repères de pays Natural Earth 1:110m. Les noms ne délimitent pas les calculs.

annual.csv donne les températures de saison (°C) et la pluie civile (mm).
Au nord la saison longue va d’avril à octobre, la courte d’avril à juillet.
Au sud, octobre à avril ou janvier, année de fin. Les mois de température
sont pondérés par leur durée. La pluie couvre toujours janvier à décembre.
mask.tif vaut 1 aux centres CRU de 0,5° retenus pendant les 44 saisons,
0 ailleurs. Chaque mois requis doit avoir au moins une station contributrice.
Les mesures sont agrégées par surface avant le calcul des scores annuels.
Ce filtre peut exclure de grands territoires. Ne pas extrapoler aux lacunes.

cells.geojson contient les carrés de 2° en WGS84. area donne les km² retenus
et quality leur part de la terre CRU de la maille en %. Sans surface retenue,
les scores sont absents. Seul mask.tif précise les pixels inclus.
Chaque GeoTIFF par profil a sept bandes, avec -9999 hors échantillon.
slope donne la pente descriptive sur 44 saisons en points par décennie.
status vaut +1 pour un progrès persistant, -1 pour un recul et 0 sinon.
low et high encadrent les six écarts en points de 2006–2015 et 2016–2025
face à 1982–1991 en donnant 50, 70 et 90 % de poids à la température.
Les six écarts doivent tous atteindre +5 ou tous atteindre au plus -5.
score_1991, score_2015 et score_2025 donnent les moyennes sur les dix ans
qui se terminent cette année, avec un poids de 70 % pour la température.

zones.csv regroupe les mailles de même signe partageant un côté. Les aires
sont en km², les scores pondérés par la surface retenue. La clé de jointure
est profile avec id de zone. Le centre est un identifiant de maille.
checks.csv donne les écarts de score en points entre 1982–1991 et 2016–2025
sur les mêmes surfaces pour les régions et au point pour NASA POWER.
Les points hors masque n’ont pas de comparaison. Ces comparaisons portent
sur l’échelle et les produits, sans validation d’une prévision agricole.
manifest.json contient les paramètres, la provenance, les 35 fenêtres
glissantes et les résultats affichés. sha256.json vérifie les fichiers.
"""


@lru_cache(maxsize=1)
def bundle() -> bytes:
    data = report()
    grid = earth_grid.load()
    files = _tables(data, grid)
    files.update(_profiles(data))
    files["mask.tif"] = _raster({"retained": grid["mask"]}, 0.5)
    files["annual.csv"] = _annual(grid, [c["id"] for c in data["cells"]])
    files["manifest.json"] = _json(data)
    files["LIRE.txt"] = README.encode()
    files["sha256.json"] = _json({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, content in files.items():
            save(archive, name, content)
    return out.getvalue()
