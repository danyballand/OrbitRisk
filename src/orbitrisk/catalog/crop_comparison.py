"""Read the five archived regional replays without fitting models on the server."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, harvest
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import crop_comparison as compare
from orbitrisk.timeseries import forecast

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read(f"{crop}.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != crop or data["horizon"] != 7:
        raise ValueError("Édition du comparatif incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def flatten(row: Data) -> Data:
    flat = row.copy()
    probabilities = flat.pop("probabilities")
    flat.update(flat.pop("features", {}))
    for model in compare.METHODS:
        flat["p_" + model] = probabilities[model] if probabilities else None
    return flat


def scores(data: Data) -> list[Data]:
    rows = []
    for panel in ("retrospective", "dated"):
        if panel == "dated" and not data["dated"]:
            continue
        result = data if panel == "retrospective" else data["dated_detail"]
        slices = [("all", "", result["summary"]), ("calibrated_only", "", result["adjusted"])]
        for scope in ("annual", "without_year"):
            slices.extend((scope, year, value) for year, value in result[scope].items())
        for scope, year, stats in slices:
            for model in compare.METHODS:
                rows.append(
                    dict(
                        crop=data["crop"],
                        panel=panel,
                        scope=scope,
                        year=year,
                        model=model,
                        **{k: v for k, v in stats.items() if k not in ("mean", "brier")},
                        brier=stats["brier"][model],
                        mean=stats["mean"][model],
                    )
                )
    return rows


README = """OrbitRisk · Comparateur des rendements au 1er juillet

Chaque ligne de predictions.csv et predictions.geojson décrit un département et
une campagne de 2019 à 2025. Les colonnes p_ expriment le risque entre 0 et 1.
actual indique une baisse du rendement par hectare d’au moins 10 % par rapport
à la moyenne des cinq campagnes précédentes. change_pct est en pourcentage.
Un champ vide indique une valeur inconnue. reason explique chaque abstention.

Les estimations sont rétrospectives. Les observations jusqu’à mai peuvent
avoir été révisées depuis. La végétation et l’eau du sol sont des indicateurs
de l’environnement du département, toutes cultures confondues.
reference_ha est la surface de la culture deux ans auparavant. area_ha et
actual concernent la récolte finale et ne participent jamais à la prévision.
Les petites surfaces pèsent autant dans les scores que les grandes.

manifest.json décrit les variables, les résultats et les empreintes des données.
Les identifiants département-année de folds.json renvoient à observations.json.
L’apprentissage exclut toute la région testée et s’arrête au plus tard en N−2.
Le modèle weather utilise la seule météo, logistic ajoute la végétation et l’eau.
calibrated ajuste cette logistique sur des campagnes antérieures. Si les données
manquent, il reprend frequency, la fréquence d’apprentissage, et calibrated vaut
faux. calibration_weight mesure le poids du signal local sur l’échelle logit.
Une valeur nulle signifie que seule la fréquence est corrigée. signal_n compte
les cas vérifiés avec un poids positif. Les arbres trees et boosting utilisent
les mêmes variables que logistic.

Dans scores.csv, comparer les modèles à panel, scope et year identiques.
all regroupe toutes les campagnes, annual en isole une, without_year la retire
du bilan et calibrated_only garde les recalibrages effectifs. Un Brier plus
faible est préférable. 0,25 correspond à un pronostic constant de 50 %.
Dans reliability.csv, les tranches incluent leur borne basse et excluent leur
borne haute, sauf la dernière qui inclut 1. Les cas ne sont pas indépendants.

Pour la vigne, dated_predictions et dated_folds décrivent un contrôle distinct
basé sur la météo des stations et Sentinel-2 sur des vignes de la phase 46.
Les versions des images précèdent le 1er juillet du test externe. Les validations
internes réutilisent ces versions, parfois rééditées depuis l’année de validation.
Les dates de publication des masques parcellaires restent incertaines.
Ne pas additionner ces résultats aux observations rétrospectives.
Aucune alerte n’est déclenchée.
"""


@lru_cache(maxsize=5)
def _export(crop: harvest.Crop, version: str) -> bytes:
    data = report(crop)
    out = BytesIO()
    with ZipFile(SNAPSHOT) as src, ZipFile(coverage.SNAPSHOT) as geo:
        files = {
            k: fields._verified(geo, k, v)
            if k == "boundaries.geojson"
            else fields._verified(src, crop + "/" + k, v)
            for k, v in data["files"].items()
        }
    boundaries = json.loads(files["boundaries.geojson"])
    geometry = {f["properties"]["code"]: f["geometry"] for f in boundaries["features"]}
    rows = [dict(crop=crop, **flatten(row)) for row in compare.rows(data["sites"])]
    files["predictions.csv"] = csv_table(rows)
    files["predictions.geojson"] = forecast._json(
        dict(
            type="FeatureCollection",
            features=[
                dict(
                    type="Feature",
                    id=f"{crop}-{r['department']}-{r['year']}",
                    properties=r,
                    geometry=geometry[r["department"]],
                )
                for r in rows
            ],
        )
    )
    files["scores.csv"] = csv_table(scores(data))
    reliability = [dict(panel="retrospective", **r) for r in data["reliability"]]
    if data["dated"]:
        files["dated_predictions.csv"] = csv_table(
            [flatten(r) for r in json.loads(files["dated_predictions.json"])]
        )
        reliability.extend(dict(panel="dated", **r) for r in data["dated_detail"]["reliability"])
    files["reliability.csv"] = csv_table(reliability)
    files["LIRE.txt"] = README.encode()
    files["manifest.json"] = forecast._json(data)
    files["sha256.json"] = forecast._json(
        {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    )
    with ZipFile(out, "w") as archive:
        for name, body in files.items():
            save(archive, name, body)
    return out.getvalue()


def bundle(crop: harvest.Crop) -> bytes:
    return _export(crop, report(crop)["version"])
