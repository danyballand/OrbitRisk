"""Local risk comparisons and self-contained exports for the vineyard explorer."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    coverage,
    daily_signals,
    fields,
    soil_water,
    training,
    wine_calendar,
    wine_models,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast, wine_neighbors

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("wine_local.zip")
RETROSPECTIVE = (training.SNAPSHOT, daily_signals.SNAPSHOT, soil_water.SNAPSHOT)


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition des comparaisons locales incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def _tables(data: Data) -> dict[str, list[Data]]:
    scores: list[Data] = []
    for year, results in {"all": data["summary"], **data["annual"]}.items():
        for panel, group in results.items():
            for stats in group:
                base = {k: v for k, v in stats.items() if k != "methods"}
                for m in data["models"][panel]:
                    scores.append(
                        dict(year=year, panel=panel, model=m, **base, **stats["methods"][m])
                    )
    predictions: list[Data] = []
    links: list[Data] = []
    graph = {s["code"]: s["neighbors"] for s in data["sites"]}
    for panel in data["models"]:
        sample = wine_neighbors.rows(data["sites"], panel)
        for link in wine_neighbors.pairs(sample, graph):
            result = link.pop("results")
            links.append(
                dict(
                    edge=link["department_a"] + "-" + link["department_b"],
                    **link,
                    **{"score_" + k: v for k, v in result.items()},
                )
            )
        for row in sample:
            x = row.pop("x")
            if panel == "dated":
                x = {k: x[k] for k in data["features"]["dated"]["local"] if k in x}
                row.pop("ndvi_years")
            values = row.pop("probabilities") or {}
            for key in ("years", "ndvi_years", "frost_dates"):
                if key in row:
                    row[key] = " ".join(str(y) for y in row[key])
            predictions.append(row | x | {"p_" + m: p for m, p in values.items()})
    return dict(
        predictions=predictions, pairs=links, scores=scores, sensitivity=data["sensitivity"]
    )


def _layers(data: Data, raw: bytes) -> dict[str, bytes]:
    boundaries = {f["id"]: f["geometry"] for f in json.loads(raw)["features"]}
    forecasts = []
    points = {s["code"]: [s["lon"], s["lat"]] for s in data["sites"]}
    edges = []
    for site in data["sites"]:
        a = site["code"]
        for neighbor in site["neighbors"]:
            b = neighbor["code"]
            if a < b:
                link = a + "-" + b
                edges.append(
                    dict(
                        type="Feature",
                        id=link,
                        geometry=dict(type="LineString", coordinates=[points[a], points[b]]),
                        properties=dict(
                            edge=link,
                            department_a=a,
                            department_b=b,
                            km=neighbor["km"],
                            same_station=neighbor["same_station"],
                        ),
                    )
                )
        for r in site["seasons"]:
            props = dict(
                department=a,
                name=site["name"],
                region=site["region"],
                station=site["station"],
                year=r["year"],
                actual=r["actual"],
                change_pct=r["change_pct"],
            )
            for i in r["issues"]:
                for panel, models in data["models"].items():
                    for m in models:
                        key = f"{panel}_{m}_{i['horizon']:02d}"
                        props[key] = (i[panel]["probabilities"] or {}).get(m)
            forecasts.append(props)
    return dict(
        predictions=coverage._layer(forecasts, "department", boundaries),
        neighbors=forecast._json(dict(type="FeatureCollection", features=edges)),
    )


README = """OrbitRisk · Comparaisons viticoles entre départements proches · 2021–2025

Lire les codes départementaux, de station et de région comme du texte. Les
valeurs vides sont inconnues ou sans objet. actual vaut 1 pour une baisse de
rendement par hectare d’au moins 10 % par rapport aux cinq années précédentes.

predictions.csv associe un département, une année, une échéance et un volet.
Les probabilités p_ sont entre 0 et 1. Les prévisions d’un même volet portent
sur les mêmes exemples. reason explique les abstentions. Les relevés couvrent
mars à M−2. Les séries météo historiques ont au moins trois printemps sur cinq.
years contient les années retenues. Les delta_ sont des écarts aux médianes.
frost_dates liste les jours sous 0 °C. late_frost les compte depuis avril,
frost_spell donne la plus longue série et last_frost le rang du dernier gel
depuis le 1er mars inclus (0 si aucun). Les données météo et les rendements
d’apprentissage doivent être disponibles avant le jour simulé. La région testée
est exclue des récoltes d’apprentissage, limitées à N−2.

dated utilise la météo datée. raw désigne les relevés bruts. anomaly y ajoute
les écarts de température, pluie et chaleur. frost ajoute aux relevés bruts les
épisodes de gel et l’écart de jours de gel. local combine ces deux ajouts.
extended est rétrospectif. La date de diffusion des éditions des indicateurs de
sol et de végétation n’est pas garantie par available. soil ajoute à local le
stock d’eau modélisé en mm, la saturation racinaire en % et leurs écarts à la
moyenne sur cinq ans (mm et points). vegetation ajoute à local les anomalies
du NDVI MODIS et de sa variation mensuelle sur au moins trois ans (ndvi_years).
combined réunit ces mesures qui ne sont pas spécifiques aux vignes.

predictions.geojson regroupe les prévisions par département et année (suffixe
du mois 05 à 08). neighbors.geojson relie les points fixes du réseau à 150 km
ou moins, distance géodésique WGS84. Joindre pairs.csv sur edge puis filtrer
sur panel, year et horizon. Chaque paire figure une fois par date et volet.
Seules les lignes sans reason contribuent au classement. missing indique une
prévision manquante, unknown un rendement inconnu, same_station une station
partagée, same_outcome deux résultats identiques, same_station_and_outcome les
deux exclusions. score_ vaut 1 si le risque le plus élevé est bien du côté
de la baisse, 0 sinon et 0,5 pour un écart inférieur ou égal à 10⁻¹².

scores.csv agrège les scores par mois et campagne. near_auc est la moyenne des
score_ admissibles. gain_vs_raw est son écart à la météo brute du même volet.
station_auc donne un poids égal à chaque paire de stations et campagne,
year_auc à chaque année avec au moins une paire. within_year_auc utilise toutes
les distances et stations à année égale. Le Brier porte sur chaque prévision
vérifiable et diminue avec l’erreur. Les paires peuvent partager un département.
sensitivity.csv varie le rayon, limite le calcul à une région commune ou retire
une campagne à la fois sans réentraînement. Aucun seuil d’alerte n’est choisi.

manifest.json décrit les variables, la méthode et les empreintes des fichiers.
models.json conserve les ajustements et les positions train_indices à compter
de zéro dans weather_folds.json. weather.json contient les observations datées.
Les trois archives .json.gz documentent les données rétrospectives.
Sources Douanes, SYNOP Météo-France, NOAA ISD, Etalab, TerraClimate
(Abatzoglou et al., CC BY 4.0), NASA POWER et MODIS. Conserver les attributions.
"""


def bundle() -> bytes:
    data = report()
    if (
        data["calendar_sha256"] != wine_calendar.report()["version"]
        or data["models_sha256"] != wine_models.report()["version"]
    ):
        raise ValueError("Éditions météo incompatibles.")
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(wine_calendar.SNAPSHOT) as calendar,
        ZipFile(coverage.SNAPSHOT) as network,
        ZipFile(out, "w") as archive,
    ):
        save(archive, "manifest.json", forecast._json(data))
        for key, z in (
            ("models.json", src),
            ("weather.json", calendar),
            ("weather_folds.json", calendar),
            ("boundaries.geojson", network),
        ):
            body = fields._verified(z, key, data["files"][key])
            save(archive, key, body)
            if key == "boundaries.geojson":
                for name, layer in _layers(data, body).items():
                    save(archive, name + ".geojson", layer)
        for path in RETROSPECTIVE:
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != data["files"][path.name]:
                raise ValueError("Édition des archives rétrospectives incompatible.")
            save(archive, path.name, raw)
        for name, rows in _tables(data).items():
            save(archive, name + ".csv", csv_table(rows))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
