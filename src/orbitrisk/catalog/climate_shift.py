"""International climate comparisons derived from archived NASA POWER monthly aggregates."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog.fields import _verified
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import climate_shift as shift
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")
SOURCE = "NASA POWER · MERRA-2"
POINT = ("id", "name", "country", "lat", "lon")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as archive:
        raw = archive.read("report.json")
    data: Data = json.loads(raw)
    if data["schema"] != 1 or data["source"] != SOURCE or data["years"] != list(shift.YEARS):
        raise ValueError("Édition climatique incompatible.")
    return data | dict(version=hashlib.sha256(raw).hexdigest())


def _tables(data: Data) -> dict[str, bytes]:
    annual: list[Data] = []
    windows = []
    features = []
    for site in data["sites"]:
        for name, result in site["profiles"].items():
            point = {k: site[k] for k in POINT} | dict(profile=name)
            series = result["annual"]
            annual.extend(point | r for r in series)
            for i in range(len(series) - shift.SPAN + 1):
                period = series[i : i + shift.SPAN]
                windows.append(
                    point
                    | dict(start=period[0]["year"], end=period[-1]["year"])
                    | shift.average(period)
                )
            values = {
                f"{period}_{key}": result[period][key]
                for period in ("baseline", "recent", "change")
                for key in shift.METRICS
            }
            features.append(
                dict(
                    type="Feature",
                    id=site["id"] + "-" + name,
                    properties=point | values,
                    geometry=dict(type="Point", coordinates=[site["lon"], site["lat"]]),
                )
            )
    return {
        "annual.csv": csv_table(annual),
        "windows.csv": csv_table(windows),
        "changes.geojson": _json(dict(type="FeatureCollection", features=features)),
    }


README = """OrbitRisk · Évolution de la compatibilité climatique · 1982–2025

Chaque lieu représente un point de lecture sur une grille NASA POWER MERRA-2.
Les noms facilitent le repérage. Les points ne représentent pas leur pays.
Les données proviennent de NASA POWER, https://power.larc.nasa.gov/.
Les liens de requête et les empreintes des réponses journalières sont dans
sources.json. Les agrégats mensuels suffisent pour recalculer tous les scores.

monthly.csv contient les journées agrégées par mois UTC de 1981 à 2025.
temp est une moyenne en °C, rain le cumul en mm, hot le nombre de jours dont la
température maximale atteint 30 °C, soil la saturation racinaire moyenne sur
0–100 cm en fraction de 0 à 1. Les pluies mensuelles sont arrondies à 0,01 mm.

annual.csv donne une ligne par point, profil et saison. temp et soil sont les
moyennes pondérées par le nombre de jours de chaque mois. soil est ici exprimé
en pourcentage. hot compte les jours sur la saison. rain reste le cumul de
janvier à décembre de l’année indiquée, même pour l’hémisphère Sud.
Les saisons longues vont d’avril à octobre au Nord et d’octobre à avril au Sud.
Les saisons courtes vont d’avril à juillet au Nord et d’octobre à janvier au Sud.
L’année correspond au dernier mois de la saison. La première année complète
commune aux deux hémisphères est 1982.

score utilise les profils exploratoires de l’Atlas définis dans manifest.json.
La température et la pluie valent chacune 100 dans leur intervalle cible. Les
points décroissent linéairement jusqu’à zéro à 4 °C et 400 mm hors intervalle.
La température compte pour 70 % du score, ou 50 % et 90 % dans score50 et
score90. hot et soil sont présentés séparément. Ces scores ne sont ni des
probabilités, ni des prévisions de rendement ou de qualité.

windows.csv moyenne les valeurs et scores annuels sur dix années consécutives.
Deux fenêtres proches partagent des années. changes.geojson compare 1982–1991
(baseline) et 2016–2025 (recent). change donne la différence récente moins
initiale, en points pour les scores et la saturation. Filtrer par profile.
sha256.json vérifie les fichiers non compressés de cet export.
"""


@lru_cache(maxsize=1)
def _export(version: str) -> bytes:
    data = report()
    with ZipFile(SNAPSHOT) as archive:
        files = {k: _verified(archive, k, v) for k, v in data["files"].items()}
    files["monthly.csv"] = csv_table(json.loads(files["monthly.json"]))
    files.update(_tables(data))
    files["manifest.json"] = _json(data)
    files["LIRE.txt"] = README.encode()
    files["sha256.json"] = _json({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, content in files.items():
            save(archive, name, content)
    return out.getvalue()


def bundle() -> bytes:
    return _export(report()["version"])
