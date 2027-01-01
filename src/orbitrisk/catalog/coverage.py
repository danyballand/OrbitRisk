"""Offline July replay comparing training windows and geographic coverage."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import fields
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import coverage as models
from orbitrisk.timeseries import forecast

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("coverage.zip")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition du réseau incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def predictions(data: Data) -> list[Data]:
    rows = []
    for site in data["sites"]:
        base = {k: v for k, v in site.items() if k not in ("seasons", "code")}
        for r in site["seasons"]:
            row = base | {
                k: v for k, v in r.items() if k not in ("forecasts", "trajectory", "blend")
            }
            row.update({"p_" + k: v for k, v in models.probabilities(r).items()})
            for name, f in r["forecasts"].items():
                row.update({name + "_" + k: v for k, v in f.items() if k != "probability"})
            rows.append(row)
    return rows


def scores(data: Data) -> list[Data]:
    rows = []
    groups = [
        (key, year, "", stats)
        for year, scopes in ({"all": data["summary"]} | data["annual"]).items()
        for key, stats in scopes.items()
    ]
    groups.extend((k, "all", "", s) for k, s in data["subsets"].items())
    groups.extend(("region", "all", k, s) for k, s in data["regions"].items())
    for scope, year, region, stats in groups:
        for name, m in stats["methods"].items():
            low, high = m["gain_range"] or (None, None)
            rows.append(
                dict(
                    scope=scope,
                    year=year,
                    region=region,
                    method=name,
                    **{
                        k: stats[k]
                        for k in ("total", "predicted", "n", "positives", "station_years")
                    },
                    **{k: v for k, v in m.items() if k != "gain_range"},
                    gain_min=low,
                    gain_max=high,
                )
            )
    return rows


def stations(weather: Data) -> list[Data]:
    return [
        {k: v for k, v in r.items() if k != "months"} | dict(may_temp_c=r["months"][-1]["temp_c"])
        for r in weather.values()
    ]


def _layer(rows: list[Data], key: str, polygons: Data | None = None) -> bytes:
    features = []
    for row in rows:
        code = row[key]
        geometry = (
            polygons[code]
            if polygons is not None
            else dict(type="Point", coordinates=[row["lon"], row["lat"]])
        )
        features.append(
            dict(type="Feature", geometry=geometry, id=f"{code}-{row['year']}", properties=row)
        )
    return forecast._json(dict(type="FeatureCollection", features=features))


README = """OrbitRisk · Réseau météo et vigne · 1er juillet 2021–2025

Lire les codes de département, région et station comme du texte. Les données
absentes et les abstentions restent vides. Les valeurs p_ sont des probabilités
de baisse du rendement départemental par hectare d’au moins 10 % par rapport
à la moyenne des cinq campagnes précédentes. Une alerte commence à 0,5.

predictions.csv conserve les 480 cas, la température de mai, la pluie mesurée,
le gel, les jours à 25 °C ou plus et la plus longue série de ces jours de mars
à mai. La pluie couvre au moins 98 % des intervalles de chaque mois, jusqu’au
31 mai à 21 h UTC. Les températures sont relevées toutes les trois heures.
Le critère de présence viticole regarde la dernière surface positive publiée
entre N−6 et N−2. Les données de la région évaluée sont exclues de chaque
apprentissage. Les éditions des observations et des récoltes d’apprentissage
doivent précéder le 1er juillet. Les contours Etalab de 2019, dont la copie
est datée de 2026, servent de découpage fixe rétrospectif.

pilot utilise 30 sites depuis 2018, history les 30 depuis 2014, wide les
96 départements depuis 2018, full les 96 depuis 2014. isolated retire aussi
toutes les stations utilisées par la région testée. frequency est la proportion
de baisses dans l’apprentissage de full. Les autres fréquences sont fournies
pour audit. trajectory reprend le modèle satellite de la phase 35 sur les
sites d’origine. blend fait la moyenne à poids égaux de trajectory et full.

scores.csv compare les mêmes récoltes vérifiables pour toutes les méthodes
d’un groupe. national couvre les 96 départements. pilot se limite aux
30 sites en 2022–2025. satellite exige aussi la trajectoire de la phase 35.
new retient les 66 départements ajoutés et large impose une surface historique
d’au moins 1 000 ha. Les résultats region détaillent le groupe national.
Le gain soustrait le Brier du modèle à celui de frequency. Les bornes retirent
une campagne évaluable à la fois sans réentraînement. tp, fp, fn désignent
les baisses détectées, les fausses alertes et les baisses manquées.
station_brier attribue le même poids total à chaque couple station et année.
tp_station_years compte les couples distincts parmi les détections justes.
unverified_alerts compte les alertes sans résultat final vérifiable.

Les couches GeoJSON en longitude et latitude WGS 84 reprennent les mêmes
colonnes que les CSV. Filtrer predictions.geojson par year ou par as_of
pour afficher une campagne à la fois. Les polygones proviennent d’Etalab
(contours 2019 simplifiés à 1 km, géométries invalides réparées).
stations.geojson localise les observations par station et par année.

stations.csv couvre les 42 stations candidates. temp_c y donne la moyenne
du printemps, may_temp_c la température utilisée pour anticiper le rendement.
weather.json conserve les lacunes et les sources mensuelles. folds.json décrit
les entraînements et renvoie aux clés de training.json. sources.json identifie
les éditions. manifest.json fournit les résultats et les empreintes des fichiers.
Données Météo-France SYNOP, NOAA ISD, Etalab, Douanes et Copernicus Sentinel
modifiées. Étude rétrospective, inadaptée à une alerte automatique.
"""


def bundle() -> bytes:
    data = report()
    out = BytesIO()
    with ZipFile(SNAPSHOT) as src, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for key, digest in data["files"].items():
            raw = fields._verified(src, key, digest)
            save(archive, key, raw)
            if key == "weather.json":
                observations = stations(json.loads(raw))
                save(archive, "stations.csv", csv_table(observations))
                save(archive, "stations.geojson", _layer(observations, "station"))
            if key == "boundaries.geojson":
                boundaries = {f["id"]: f["geometry"] for f in json.loads(raw)["features"]}
                rows = predictions(data)
                save(archive, "predictions.csv", csv_table(rows))
                save(archive, "predictions.geojson", _layer(rows, "department", boundaries))
        save(archive, "scores.csv", csv_table(scores(data)))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
