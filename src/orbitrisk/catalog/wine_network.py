"""Access the archived 1 July vineyard network and its matched forecasts."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    coverage,
    fields,
    harvest,
    network_imagery,
    risk_weather,
    risks_sentinel,
    season,
    training,
    wine_calendar,
    wine_fusion,
    wine_risks,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast, wine_network

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")
INPUTS = (
    training.SNAPSHOT,
    harvest.SNAPSHOT,
    wine_calendar.SNAPSHOT,
    risk_weather.SNAPSHOT,
    wine_risks.SNAPSHOT,
    wine_fusion.SNAPSHOT,
    network_imagery.SNAPSHOT,
)


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine" or data["horizon"] != 7:
        raise ValueError("Édition du bilan viticole incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def image(code: str, year: int, panel: str, index: season.Index) -> bytes:
    site = next((s for s in report()["sites"] if s["code"] == code), None)
    if site:
        for row in site["seasons"]:
            if row["year"] == year:
                signal = row["panels"][panel]["sentinel"]
                if signal:
                    if site["group"] == "new":
                        return network_imagery.image(signal["preview"], index)
                    return risks_sentinel.image(signal["preview"], index)
    raise KeyError(code)


def _predictions(data: Data) -> list[Data]:
    predictions = []
    for panel in data["models"]:
        for row in wine_network.rows(data["sites"], panel):
            modis = row.pop("modis")
            imagery = row.pop("sentinel")
            probabilities = row.pop("probabilities")
            if modis:
                row.update(modis["x"], ndvi_years=" ".join(map(str, modis["years"])))
            if imagery:
                row.update(
                    imagery["x"],
                    s2_dates=" ".join(imagery["dates"]),
                    s2_available=imagery["available"],
                    windows=imagery["windows"],
                    mask_year=imagery["mask_year"],
                    preview=imagery["preview"]["key"],
                )
            if probabilities:
                row.update({"p_" + k: v for k, v in probabilities.items()})
            predictions.append(row)
    return predictions


def _scores(data: Data) -> list[Data]:
    scores = []

    def add(panel: str, scope: str, year: str, stats: Data) -> None:
        for name, value in stats["brier"].items():
            scores.append(
                dict(
                    panel=panel,
                    scope=scope,
                    year=year,
                    model=name,
                    brier=value,
                    **{k: v for k, v in stats.items() if k != "brier"},
                )
            )

    for panel in data["models"]:
        for period, summary in [("", data["summary"][panel]), *data["annual"][panel].items()]:
            for scope, stats in summary.items():
                add(panel, scope, period, stats)
        add(panel, "equal_station_year", "", data["balanced"][panel])
    for key in ("previous", "expanded"):
        add("dated", "paired_" + key, "", data["paired"][key])
    add("dated", "original_45", "", data["original"])
    return scores


def _tables(data: Data, fits: list[Data], geo: Data, archive: ZipFile) -> None:
    folds = [
        {
            k: f[k]
            for k in (
                "panel",
                "fold",
                "as_of",
                "region",
                "train_n",
                "last_year",
                "train_positives",
                "reason",
            )
        }
        | dict(test_n=len(f["test_indices"]), excluded_stations=" ".join(f["excluded_stations"]))
        for f in fits
    ]
    predictions = _predictions(data)
    for name, rows in (
        ("predictions", predictions),
        ("scores", _scores(data)),
        ("stability", data["stability"]),
        ("folds", folds),
        ("sites", [dict(department=c, **v) for c, v in data["locations"].items()]),
    ):
        save(archive, name + ".csv", csv_table(rows))
    codes = {p["properties"]["code"]: p["geometry"] for p in geo["features"]}
    collection = dict(
        type="FeatureCollection",
        features=[
            dict(
                type="Feature",
                id="-".join([r["panel"], r["department"], r["as_of"]]),
                geometry=codes[r["department"]],
                properties=r,
            )
            for r in predictions
        ],
    )
    save(archive, "predictions.geojson", forecast._json(collection))


README = """OrbitRisk · Réseau viticole étendu · Simulations au 1er juillet

Une ligne de predictions.csv et predictions.geojson par département du réseau,
campagne et volet, abstentions comprises. Filtrer sur panel et year. Les codes
sont des chaînes. Dans sites.csv le point désigne le centre de la fenêtre
principale. Le risque porte sur le rendement par hectare du département entier.
Les champs p_ vont de 0 à 1. actual vaut 1 pour une baisse de 10 % ou plus
par rapport à la moyenne des cinq campagnes précédentes. change_pct est en %.
Vide indique une information inconnue. reason explique une absence de prévision.

Chaque volet utilise le même apprentissage et les mêmes vérifications pour
les trois méthodes. frequency est la proportion de baisses en apprentissage.
multi reprend les neuf variables SYNOP de mars à mai. satellite ajoute deux
mesures de mai. Les rendements vont jusqu’à N−2. La région testée et ses
stations sont exclues de l’apprentissage. Les publications doivent précéder
strictement le 1er juillet pour toutes les éditions datées.

dated · indices de végétation et d’humidité du couvert Sentinel‑2 calculés
sur des cellules de vigne. Les dates de prise et les éditions des quatre
bandes et du catalogue précèdent l’émission. Le calendrier de prises a été
reconstitué après coup. La date de publication du masque RPG N−2 est inconnue.
retrospective · mêmes indices, y compris les versions rééditées plus tard.
modis · anomalies de végétation à l’échelle du département. Les références
ndvi_years utilisent trois à cinq paires avril-mai antérieures. Les éditions
MODIS ne sont pas datées. En 2019 et 2020, le choix du poste est rétrospectif.
Les observations et les rendements d’apprentissage restent datés.
Les images de 2018 sont visibles même en l’absence de prévision.

scores.csv · l’erreur quadratique moyenne de probabilité (Brier) doit être
aussi basse que possible. observed compte les signaux exploitables, issued
les estimations et n les vérifications. total compte les demandes. Le groupe
initial contient les anciens départements et new les nouveaux. Ce filtre
concerne la vérification uniquement. original_45 décrit le test initial.
paired_previous et paired_expanded comparent sur les mêmes récoltes le réseau
d’origine et le réseau élargi. equal_station_year accorde le même poids à
chaque couple station et année. stability.csv retire du bilan à tour de rôle
l’année indiquée sans réentraînement. Les gains sont positifs si satellite
réduit l’erreur. Les volets se recouvrent, ne pas sommer leurs effectifs.

folds.csv résume les apprentissages de models.json. fold désigne la position
dans folds.json et train_indices et test_indices les lignes de train et test
en commençant à zéro. Pour retrouver les entrées, utiliser dans features.json
la clé station-année-7 et observed.x, dans modis.json la clé département-année
et dans sentinel.json cette même clé suivie de -retrospective ou de la date
d’émission du groupe précédée d’un tiret. Cette date vaut aussi pour chaque
exemple historique de l’apprentissage. Les clés des aperçus commençant par
pixels/ sont dans inputs/wine_calendar.zip, celles commençant par network/
dans inputs/network_imagery.zip. Chaque carte conserve deux grilles de
128 × 128 octets, NDVI puis NDMI. Diviser les codes de 0 à 200 par 100,
puis soustraire 1. Les codes 254 et 255 sont exclus. Les régressions utilisent
les moyennes archivées avant quantification des cartes. Les empreintes SHA‑256
des données d’origine figurent dans manifest.json.
"""


@lru_cache(maxsize=1)
def _export(version: str) -> bytes:
    data = report()
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(coverage.SNAPSHOT) as borders,
        ZipFile(wine_risks.SNAPSHOT) as risks,
        ZipFile(out, "w") as archive,
    ):
        files = {}
        for name, origin in (
            ("folds.json", src),
            ("features.json", risks),
            ("models.json", src),
            ("sentinel.json", src),
            ("modis.json", src),
            ("boundaries.geojson", borders),
        ):
            files[name] = fields._verified(origin, name, data["files"][name])
            save(archive, name, files[name])
        for path in INPUTS:
            raw = path.read_bytes()
            key = "inputs/" + path.name
            if hashlib.sha256(raw).hexdigest() != data["files"][key]:
                raise ValueError(f"Source incompatible pour {path.name}.")
            save(archive, key, raw)
        save(archive, "manifest.json", forecast._json(data))
        _tables(
            data, json.loads(files["models.json"]), json.loads(files["boundaries.geojson"]), archive
        )
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()


def bundle() -> bytes:
    return _export(report()["version"])
