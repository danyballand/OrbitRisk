"""Portable wine calibration replay, verification tables and department layer."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, wine_calendar, wine_models
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast, wine_validation

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("wine_calibration.zip")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition de calibration incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def _tables(data: Data) -> dict[str, list[Data]]:
    predictions = wine_validation.rows(data["sites"])
    for row in predictions:
        row["history_years"] = " ".join(str(y) for y in row["history_years"])
        row["local_gap"] = (
            row["calibrated"] - row["network"] if row["calibrated"] is not None else None
        )
        row["verified"] = row["actual"] is not None and row["calibrated"] is not None
    scores: list[Data] = []
    bins: list[Data] = []
    for year, summary in {"all": data["summary"], **data["annual"]}.items():
        for stats in summary:
            group = {k: v for k, v in stats.items() if k != "methods"}
            for model in data["models"]:
                key = dict(year=year, horizon=stats["horizon"], model=model)
                metrics = stats["methods"][model]
                scores.append(key | group | {k: v for k, v in metrics.items() if k != "bins"})
                bins.extend(key | b for b in metrics["bins"])
    return dict(predictions=predictions, scores=scores, calibration=bins)


def _layer(data: Data, raw: bytes) -> bytes:
    boundaries = {f["id"]: f["geometry"] for f in json.loads(raw)["features"]}
    forecasts = []
    for s in data["sites"]:
        for r in s["seasons"]:
            props = dict(
                department=s["code"],
                region=s["region"],
                name=s["name"],
                year=r["year"],
                actual=r["actual"],
                change_pct=r["change_pct"],
            )
            for i in r["issues"]:
                for k in (*data["models"], "weight", "history_n", "network_n", "reason"):
                    props[f"{k}_{i['horizon']:02d}"] = i[k]
            forecasts.append(props)
    return coverage._layer(forecasts, "department", boundaries)


README = """OrbitRisk · Calibration des prévisions viticoles météo · 2021–2025

Le résultat actual vaut 1 quand le rendement par hectare du département baisse
d’au moins 10 % par rapport à la moyenne des cinq campagnes précédentes.
Les cases vides représentent les valeurs inconnues ou les calculs impossibles.
Conserver les codes départementaux, régionaux et de station au format texte.

predictions.csv contient une ligne par département et échéance, même si la
prévision météo ou sa correction manque. Le champ reason en indique le motif.
verified identifie les cas avec correction et résultat connu, seuls retenus
pour comparer les cinq méthodes. predictions.geojson regroupe les quatre
dates par département et campagne. Les suffixes 05 à 08 désignent les mois.
Les probabilités sont des fractions entre 0 et 1.

frequency est la part de baisses à l’apprentissage, raw la régression météo
et calibrated sa probabilité après décalage des log-cotes de la valeur offset.
network est la moyenne des probabilités corrigées des network_n départements
hors région cible ayant une prévision, y compris les résultats inconnus.
Il s’agit d’un repère propre à chaque région exclue, sans pondération par surface.
local_gap vaut calibrated moins network. Le mélange blended ajoute au réseau
une fraction weight de cet écart. Multiplier un écart par 100 pour le lire
en points de pourcentage.

La météo va de mars au mois M−2. Les données doivent être publiées avant
le 1er du mois M. Les récoltes d’apprentissage ne dépassent jamais N−2.
La calibration utilise les prévisions des campagnes passées au même mois
sur les autres régions, avec au moins deux années, 30 cas et les deux classes.
history_available est la plus récente date de disponibilité parmi ces cas.
Toutes les régressions du réseau excluent à la fois la région cible et celle
dont elles prévoient le risque. Le champ weight est ajusté sur ce seul passé.

scores.csv compare les méthodes sur les mêmes cas vérifiables de chaque mois.
issued compte les prévisions météo, predicted les corrections et n les cas
vérifiés. Le Brier est la moyenne des erreurs de probabilité au carré. Il se
décompose en level_error (biais annuel au carré pondéré par les effectifs)
et local_error (dispersion des erreurs autour de chaque biais annuel).
bias est la moyenne signée des erreurs. station_brier donne le même poids
à chaque couple station et année. within_year_auc limite le classement aux
paires de la même année. tp_50 et fp_50 comptent les baisses détectées et les
fausses alertes au seuil fixe de 50 % pour le seul mois choisi. Aucun seuil
n’est sélectionné sur les résultats. Les colonnes de calibration.csv regroupent les risques
par tranches de 20 points, borne haute exclue sauf à 100 %.
Le même département peut être observé à plusieurs dates et années. Ne pas
additionner les effectifs des mois pour compter les récoltes distinctes.

weather_folds.json contient les données datées de chaque ajustement. Les
doubles exclusions, leurs coefficients, les historiques et les moyennes sont
dans adjustments.json. manifest.json reprend les résultats et les empreintes
des fichiers d’audit. Sources de la phase 38, Douanes, Météo-France SYNOP,
NOAA ISD et contours départementaux Etalab. Aucune donnée satellite dans ce test.
"""


def bundle() -> bytes:
    data = report()
    if (
        data["calendar_sha256"] != wine_calendar.report()["version"]
        or data["models_sha256"] != wine_models.report()["version"]
    ):
        raise ValueError("Édition des prévisions d’origine incompatible.")
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(wine_calendar.SNAPSHOT) as calendar,
        ZipFile(coverage.SNAPSHOT) as network,
        ZipFile(out, "w") as archive,
    ):
        sources = {
            "weather_folds.json": calendar,
            "adjustments.json": src,
            "boundaries.geojson": network,
        }
        save(archive, "manifest.json", forecast._json(data))
        for key, origin in sources.items():
            body = fields._verified(origin, key, data["files"][key])
            save(archive, key, body)
            if key == "boundaries.geojson":
                save(archive, "predictions.geojson", _layer(data, body))
        for name, rows in _tables(data).items():
            save(archive, name + ".csv", csv_table(rows))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
