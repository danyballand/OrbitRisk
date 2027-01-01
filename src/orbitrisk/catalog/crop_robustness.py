"""Offline sensitivity audit of the archived July comparison and dated wine panel."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import crop_comparison, fields, harvest
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import crop_comparison as compare
from orbitrisk.timeseries import crop_robustness as robustness
from orbitrisk.timeseries import forecast

Data = dict[str, Any]


def _panels(source: Data) -> dict[str, list[Data]]:
    result = {"retrospective": compare.rows(source["sites"])}
    if source["dated"]:
        key = "dated_predictions.json"
        with ZipFile(crop_comparison.SNAPSHOT) as z:
            raw = fields._verified(z, "wine/" + key, source["files"][key])
        result["dated"] = json.loads(raw)
    return result


@lru_cache(maxsize=5)
def _report(crop: harvest.Crop, comparison_version: str) -> Data:
    source = crop_comparison.report(crop)
    panels = {}
    for key, records in _panels(source).items():
        result = robustness.evaluate(records)
        expected = source["summary"] if key == "retrospective" else source["dated"]
        if any(
            result[k] != expected[k]
            for k in ("n", "issued", "positives", "calibrated_n", "signal_n")
        ) or any(result["models"][m]["brier"] != expected["brier"][m] for m in robustness.FIXED):
            raise ValueError("Écart avec les résultats archivés de la phase 51.")
        panels[key] = result
    data = dict(
        schema=1,
        crop=crop,
        label=source["label"],
        comparison_version=comparison_version,
        panels=panels,
        methods=list(robustness.METHODS),
        horizon=source["horizon"],
        policy=dict(
            min_history=robustness.MIN_HISTORY,
            lag=robustness.LAG,
            percentiles=[5, 95],
            unit="year",
            alerts=False,
        ),
    )
    return data | dict(version=hashlib.sha256(forecast._json(data)).hexdigest())


def report(crop: harvest.Crop) -> Data:
    return _report(crop, crop_comparison.report(crop)["version"])


README = """OrbitRisk · Fiabilité des prévisions agricoles au 1er juillet

Chaque calcul porte sur les mêmes prévisions de baisse du rendement à l’hectare
d’au moins 10 % par rapport aux cinq campagnes précédentes. Comparer les lignes
à panel et culture identiques. Les cas du contrôle daté de la vigne peuvent
aussi apparaître dans le bilan rétrospectif. Ne pas additionner les deux volets.
Les séries rétrospectives ont pu être révisées depuis les campagnes simulées.
Dans le contrôle daté, les éditions météo et Sentinel-2 précèdent l’échéance
externe. Les validations internes peuvent utiliser des rééditions, et les dates
de publication des masques restent incertaines.

predictions.csv conserve les prévisions émises, y compris les résultats encore
inconnus. Seuls les cas vérifiables entrent dans les scores. Les probabilités
sont entre 0 et 1. Les codes géographiques sont du texte. calibration_weight
est le poids du signal local dans la logistique recalibrée, sur l’échelle logit.
Zéro indique une correction de la fréquence seule et un champ vide un repli
sur la fréquence brute. signal_n compte les vérifications avec poids positif.
Ce poids ne permet pas de mesurer la contribution propre du satellite.

models.csv donne le Brier et le gain face à la fréquence historique, positif
quand on réduit l’erreur. bias est le risque moyen moins le taux de baisse.
low et high donnent les centiles 5 et 95 du gain en tirant avec remise des
campagnes entières, à effectif de campagnes constant. Les modèles et décisions
restent figés. Ces bornes de sensibilité ne garantissent pas la précision
future. Les campagnes peuvent partager des chocs et des références historiques.

exclusions.csv retire tour à tour une campagne ou une région du bilan.
Les mesures restantes gardent le même poids par couple département-campagne.
stable indique un gain positif qui résiste à ces retraits et dont le centile
bas est positif. fragile indique un autre gain positif. behind indique une
égalité ou une perte face au repère frequency, marqué reference.

annual.csv donne les sept méthodes, dont adaptive. Cette dernière choisit
chaque année le plus faible Brier annuel moyen national jusqu’à N−2, à partir
de deux campagnes. La fréquence gagne les égalités et sert de repli.
history contient les années admises, ranking_brier la moyenne passée de chaque
méthode fixe si le recul suffit. Le choix national peut inclure les anciens
résultats de la région évaluée. La règle n’est pas validée sur des années inédites.

manifest.json rassemble le rapport et la version du comparatif d’origine.
sha256.json vérifie les fichiers de cette archive. Aucune alerte n’est activée.
"""


@lru_cache(maxsize=5)
def _bundle(crop: harvest.Crop, version: str) -> bytes:
    data = report(crop)
    models, predictions = [], []
    annual: list[Data] = []
    exclusions: list[Data] = []
    for panel, records in _panels(crop_comparison.report(crop)).items():
        result = data["panels"][panel]
        prefix = dict(crop=crop, panel=panel)
        for method, stats in result["models"].items():
            counts = {
                k: result[k] for k in ("n", "issued", "positives", "calibrated_n", "signal_n")
            }
            models.append(dict(**prefix, model=method, **counts, **stats))
        for key, rows in (("annual", annual), ("exclusions", exclusions)):
            for group in result[key]:
                base = dict(**prefix, n=group["n"], positives=group["positives"])
                for m in robustness.METHODS:
                    row = base | dict(
                        model=m,
                        brier=group["brier"][m],
                        mean=group["mean"][m],
                        gain=group["gain"][m],
                    )
                    if key == "annual":
                        row.update(
                            year=group["year"],
                            chosen=group["chosen"],
                            reason=group["reason"],
                            history=" ".join(map(str, group["history"])),
                            ranking_brier=(group["ranking"] or {}).get(m),
                        )
                    else:
                        row.update(dimension=group["dimension"], omitted=group["omitted"])
                    rows.append(row)
        choices = {a["year"]: a["chosen"] for a in result["annual"]}
        for r in records:
            p = r["probabilities"]
            if p is None:
                continue
            chosen = choices[r["year"]]
            predictions.append(
                dict(
                    **prefix,
                    department=r["department"],
                    region=r["region"],
                    station=r.get("station"),
                    year=r["year"],
                    actual=r["actual"],
                    chosen=chosen,
                    calibrated=r["calibrated"],
                    calibration_weight=r["calibration_weight"],
                    **{"p_" + m: p[m] for m in robustness.FIXED},
                    p_adaptive=p[chosen],
                )
            )
    files = {
        "manifest.json": forecast._json(data),
        "models.csv": csv_table(models),
        "annual.csv": csv_table(annual),
        "exclusions.csv": csv_table(exclusions),
        "predictions.csv": csv_table(predictions),
        "LIRE.txt": README.encode(),
    }
    files["sha256.json"] = forecast._json(
        {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    )
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, body in files.items():
            save(archive, name, body)
    return out.getvalue()


def bundle(crop: harvest.Crop) -> bytes:
    return _bundle(crop, report(crop)["version"])
