"""Read the pinned multirisk forecasts and export the precise input vintages."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, risk_weather, wine_calendar
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast, wine_risks

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition du bilan multirisque incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def _predictions(data: Data) -> list[Data]:
    predictions = []
    for row in wine_risks.rows(data["sites"]):
        observed = row.pop("observed")
        probabilities = row.pop("probabilities")
        effects = row.pop("effects")
        if observed:
            row.update({k: v for k, v in observed.items() if k not in ("dates", "x")})
            row.update(observed["x"])
        if probabilities:
            row.update({"p_" + k: v for k, v in probabilities.items()})
            row.update({"delta_" + k: v for k, v in effects.items()})
        predictions.append(row)
    return predictions


def _tables(data: Data, fits: list[Data], geo: Data, output: ZipFile) -> None:
    scores = []
    for group, summary in [
        *[(name, data[name]) for name in ("summary", "common", "large", "high_coverage")],
        *data["annual"].items(),
    ]:
        for h, row in summary.items():
            for method, brier in row["brier"].items():
                scores.append(
                    dict(
                        cohort=group,
                        horizon=h,
                        model=method,
                        brier=brier,
                        **{k: v for k, v in row.items() if k != "brier"},
                    )
                )
    daily = [
        dict(series_key=key, station=key.split("-")[0], horizon=int(key.split("-")[-1]), **day)
        for key, days in data["series"].items()
        for day in days
    ]
    folds = [
        {
            k: f[k]
            for k in (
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
        ("scores", scores),
        ("stability", data["stability"]),
        ("days", daily),
        ("folds", folds),
    ):
        save(output, name + ".csv", csv_table(rows))
    codes = {p["properties"]["code"]: p["geometry"] for p in geo["features"]}
    collection = dict(
        type="FeatureCollection",
        features=[
            dict(
                type="Feature",
                id=row["department"] + "-" + row["as_of"],
                geometry=codes[row["department"]],
                properties=row,
            )
            for row in predictions
        ],
    )
    save(output, "predictions.geojson", forecast._json(collection))


README = """OrbitRisk · Quatre risques au vignoble · Prévisions du 1er mai au 1er août

La cible est une perte de rendement départemental par hectare d’au moins 10 %
comparée aux cinq campagnes précédentes. Les probabilités vont de 0 à 1.
Le champ change_pct est exprimé en pourcentage. Les valeurs vides sont inconnues.
Les codes de station, de département et de région sont du texte.

predictions.csv et predictions.geojson contiennent les mêmes 1 920 demandes.
Filtrer par as_of avant de cartographier. Chaque département est représenté
par un seul poste SYNOP. La température des ceps et l’eau du sol sont inconnues.
Les valeurs p_ comparent des modèles ajustés sur les mêmes observations.
Les delta_ donnent la probabilité multirisque moins la probabilité du modèle
réentraîné sans le groupe concerné. Multiplier par 100 pour lire des points
de pourcentage. Ni effet causal ni contributions additives.

days.csv contient les séries des campagnes testées retenues pour les indicateurs.
Joindre sur series_key. Les extrêmes journaliers sont ceux de huit mesures
espacées de trois heures en UTC. Les cumuls de pluie couvrent 00 à 00 UTC.
Une lacune interrompt une série. La dernière journée de pluie est exclue car
sa clôture requerrait une archive du mois suivant. Il faut 95 % des journées
complètes pour chaque mesure, en plus des contrôles du calendrier viticole.

Gel < 0 °C, chaleur ≥ 30 °C, jour sec < 1 mm, forte pluie ≥ 20 mm. La série
sèche est un indicateur météo. hot_dry_days compte les jours chauds au sein
d’une séquence sèche de cinq jours ou plus. Les retraits du sec et de la
chaleur suppriment aussi cette variable. peak5_mm est le cumul maximum de
cinq jours de pluie renseignés, jours sans pluie inclus.

scores.csv détaille les erreurs quadratiques moyennes de probabilité (Brier).
Un score plus bas est préférable. summary couvre toutes les prévisions,
common les cas prévus aux quatre dates, large les surfaces historiques
d’au moins 1 000 ha et high_coverage les séries de test à au moins 98 %.
Ces sous-ensembles de contrôle ne changent pas les entraînements.
Les résultats annuels sont aussi fournis. Ne pas additionner les échéances.

stability.csv porte sur les récoltes vérifiables aux quatre dates. all conserve
toutes ces récoltes, only retient une année, except la retire du bilan et
equal_station_year donne le même poids à chaque couple station et année.
Les modèles restent inchangés. Un gain_vs_weather positif signifie que le
score de Brier multirisque est inférieur à celui de la météo de référence.

folds.csv résume les apprentissages. Pour chaque entrée de models.json,
fold désigne la position dans weather_folds.json, train_indices et test_indices
les lignes utilisées, en partant de zéro. Le fichier features.json contient
les indicateurs par station, année et échéance, avec la même clé que days.csv.
Les colonnes raw_ correspondent à x dans weather_folds.json. Les modèles et
les statistiques de normalisation sont ajustés hors de la région cible, hors
de ses stations et sur les seuls rendements disponibles au plus tard en N−2.
Le fichier manifest.json contient les empreintes des fichiers de calcul.
risk_weather.zip conserve les séries d’entrée et les éditions SYNOP,
weather.json les contrôles de la météo de référence, sources.json la
provenance des rendements et du calendrier de la phase 38.

Sources Météo-France SYNOP, NOAA ISD, Douanes et contours des départements
du réseau OrbitRisk. Tests historiques, sans prévision de la récolte à venir.
"""


@lru_cache(maxsize=1)
def _export(version: str) -> bytes:
    data = report()
    if data["calendar_sha256"] != wine_calendar.report()["version"]:
        raise ValueError("Édition du calendrier incompatible.")
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(coverage.SNAPSHOT) as borders,
        ZipFile(wine_calendar.SNAPSHOT) as calendar,
        ZipFile(out, "w") as archive,
    ):
        sources = {
            "models.json": src,
            "features.json": src,
            "boundaries.geojson": borders,
            "weather_folds.json": calendar,
            "weather.json": calendar,
            "sources.json": calendar,
        }
        files = {}
        for name, z in sources.items():
            files[name] = fields._verified(z, name, data["files"][name])
            save(archive, name, files[name])
        daily = risk_weather.SNAPSHOT.read_bytes()
        if hashlib.sha256(daily).hexdigest() != data["files"]["risk_weather.zip"]:
            raise ValueError("Édition journalière incompatible.")
        save(archive, "risk_weather.zip", daily)
        save(archive, "manifest.json", forecast._json(data))
        _tables(
            data, json.loads(files["models.json"]), json.loads(files["boundaries.geojson"]), archive
        )
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()


def bundle() -> bytes:
    return _export(report()["version"])
