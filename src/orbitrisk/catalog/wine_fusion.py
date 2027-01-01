"""Pinned soil and satellite backtests, representative windows and portable audit."""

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
    frost_extra,
    risk_weather,
    risks_sentinel,
    season,
    soil_water,
    training,
    wine_calendar,
    wine_frost,
    wine_risks,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast, wine_fusion

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")
INPUTS = (
    training.SNAPSHOT,
    daily_signals.SNAPSHOT,
    soil_water.SNAPSHOT,
    wine_calendar.SNAPSHOT,
    frost_extra.SNAPSHOT,
    wine_frost.SNAPSHOT,
    risk_weather.SNAPSHOT,
    wine_risks.SNAPSHOT,
)


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition du bilan de fusion incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def image(code: str, year: int, horizon: int, panel: str, index: season.Index) -> bytes:
    selection = next(
        (
            i["panels"][panel]["sentinel"]
            for site in report()["sites"]
            if site["code"] == code
            for season_row in site["seasons"]
            if season_row["year"] == year
            for i in season_row["issues"]
            if i["horizon"] == horizon
        ),
        None,
    )
    if selection is None:
        raise KeyError(code)
    return risks_sentinel.image(selection["preview"], index)


def _predictions(data: Data) -> list[Data]:
    predictions = []
    for panel in data["models"]:
        for row in wine_fusion.rows(data["sites"], panel):
            env = row.pop("environment")
            imagery = row.pop("sentinel")
            probabilities = row.pop("probabilities")
            if env is not None:
                row.update(env["x"], ndvi_years=" ".join(map(str, env["years"])))
            if imagery is not None:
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


def _tables(data: Data, fits: list[Data], geo: Data, output: ZipFile) -> None:
    scores = []
    for panel in data["models"]:
        for group, summary in [
            ("summary", data["summary"][panel]),
            ("common", data["common"][panel]),
            *data["annual"][panel].items(),
        ]:
            for h, row in summary.items():
                for method, brier in row["brier"].items():
                    scores.append(
                        dict(
                            panel=panel,
                            cohort=group,
                            horizon=h,
                            model=method,
                            brier=brier,
                            **{k: v for k, v in row.items() if k != "brier"},
                        )
                    )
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
        ("scores", scores),
        ("stability", data["stability"]),
        ("folds", folds),
    ):
        save(output, name + ".csv", csv_table(rows))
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
    save(output, "predictions.geojson", forecast._json(collection))


README = """OrbitRisk · Phase 45 · Vigne, sol et satellites

L’événement étudié est une baisse du rendement départemental par hectare d’au moins
10 % par rapport aux cinq récoltes précédentes. actual vaut 1 en cas de baisse.
Les probabilités p_ sont comprises entre 0 et 1. change_pct est en pourcentage.
Les champs vides indiquent une information absente. Lire les codes en texte.
Dans predictions.csv et predictions.geojson, choisir un panel et une date as_of.
Les 2 320 lignes comprennent toutes les abstentions, avec leur motif.

Comparer les modèles à l’intérieur d’un même volet et d’une même échéance.
frequency donne la proportion de baisses sur le même apprentissage.
multi utilise les neuf variables de la phase 44. Il est réentraîné sur les
mêmes lignes que chaque ajout, hors de la région cible et de ses stations.
Les colonnes exactes et les règles figurent dans manifest.json.
Les observations supplémentaires portent sur le mois M−2. Les entrées météo
vont de mars à ce mois, avec les mêmes contrôles journaliers qu’en phase 44.

regional · 96 départements, rétrospectif. soil ajoute le stock TerraClimate
(mm) et la saturation racinaire NASA POWER (%) avec leurs écarts sur cinq ans
(mm et points). vegetation ajoute les écarts du NDVI MODIS Aqua et de sa
variation mensuelle par rapport aux mois homologues de ndvi_years. environment
combine les deux ajouts. Ces éditions ne sont pas garanties à la date du test.
dated · 10 départements pilotes. sentinel ajoute le NDVI et le NDMI de vigne
Sentinel‑2. Les acquisitions et les éditions précèdent strictement la date de
simulation. Le masque RPG est décalé de deux campagnes, sans preuve exacte de
sa date de publication. Les prises supplémentaires ciblées sur le gel sont exclues.
combined · mêmes pilotes, rétrospectif. Les rééditions et les prises supplémentaires
sont admises. fusion combine multi, les indicateurs régionaux et Sentinel‑2.
Le NDMI décrit la végétation, pas l’humidité mesurée dans le sol.

scores.csv donne les erreurs quadratiques moyennes par modèle (Brier, plus
faible = meilleur). n compte les vérifications, issued les prévisions. summary
couvre toutes les prévisions, common les récoltes prévues aux quatre dates.
Ne pas additionner les dates. stability.csv retire une campagne du bilan
(except_year), sans réentraînement. Vide, cette colonne indique le bilan entier.
gain_vs_multi positif indique une amélioration. equal_station_year donne le
même poids à chaque couple station et campagne dans le bilan entier.

Dans models.json, fold indexe weather_folds.json, train_indices et test_indices
indexent train et test à partir de zéro, après les filtres météo et de ce volet.
folds.csv résume les effectifs. Les valeurs sont dans features.json (clé
station-année-échéance, observed.x), environment.json (département-année-échéance)
et sentinel.json (même clé suivie de -combined ou de -AAAA-MM-JJ, date d’émission
du pli, y compris pour ses exemples d’apprentissage). Chaque entrée satellite
conserve les prises, leurs dates, les contrôles de couverture et les empreintes.
Les cartes pixels/ se trouvent dans inputs/wine_calendar.zip, les cartes extra/
dans inputs/frost_extra.zip. Deux grilles de 128 × 128 octets, NDVI puis NDMI,
valeurs de 0 à 200 à diviser par 100 puis diminuer de 1. 254 et 255 sont exclus.
Les fichiers sources locaux sont sous inputs/. Empreintes SHA‑256 dans manifest.json.

Simulations historiques exploratoires. Les petits effectifs, les fenêtres de vigne
et les capteurs de portée différente limitent la généralisation des résultats.
"""


@lru_cache(maxsize=1)
def _export(version: str) -> bytes:
    data = report()
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(coverage.SNAPSHOT) as borders,
        ZipFile(wine_calendar.SNAPSHOT) as calendar,
        ZipFile(wine_risks.SNAPSHOT) as risks,
        ZipFile(out, "w") as archive,
    ):
        files = {}
        for name, origin in (
            ("weather_folds.json", calendar),
            ("features.json", risks),
            ("models.json", src),
            ("sentinel.json", src),
            ("environment.json", src),
            ("boundaries.geojson", borders),
        ):
            files[name] = fields._verified(origin, name, data["files"][name])
            save(archive, name, files[name])
        for path in INPUTS:
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != data["files"]["inputs/" + path.name]:
                raise ValueError(f"Source incompatible pour {path.name}.")
            save(archive, "inputs/" + path.name, raw)
        save(archive, "manifest.json", forecast._json(data))
        _tables(
            data, json.loads(files["models.json"]), json.loads(files["boundaries.geojson"]), archive
        )
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()


def bundle() -> bytes:
    return _export(report()["version"])
