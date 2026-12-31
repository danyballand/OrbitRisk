"""Portable departmental alert replay. Viewing and exporting never retrain models."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import harvest
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, training

SNAPSHOT = Path(__file__).with_name("alerts.zip")
Data = dict[str, Any]


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read(f"{crop}.json")
    result: Data = json.loads(body)
    if result["crop"] != crop or result["schema"] != 1:
        raise ValueError("Édition des alertes incompatible.")
    return dict(**result, version=hashlib.sha256(body).hexdigest())


def scores(data: Data) -> list[Data]:
    """Keep annual map coverage separate from retrospective matched comparisons."""
    result = []
    for period in data["periods"]:
        for method, score in period["scores"].items():
            result.append(
                dict(
                    scope="map", month=period["month"], year=period["year"], method=method, **score
                )
            )
    for summary in data["summary"]:
        for scope, groups in (
            ("paired", {"all": summary["scores"], **summary["annual"]}),
            ("decided", {"all": summary["decided"]}),
            ("without_year", summary["without_year"]),
        ):
            for year, group in groups.items():
                for method, score in group.items():
                    result.append(
                        dict(scope=scope, month=summary["month"], year=year, method=method, **score)
                    )
    if data["pilot"]:
        for horizon in data["pilot"]["horizons"]:
            for method, score in horizon["scores"].items():
                result.append(
                    dict(scope="pilot", month=horizon["month"], year="all", method=method, **score)
                )
    return result


def thresholds(data: Data) -> list[Data]:
    rows = []
    for p in data["periods"]:
        c = p["calibration"]
        test = p["scores"]["alert"]
        historic = c["historical"] or {}
        rows.append(
            dict(
                year=p["year"],
                month=p["month"],
                as_of=c["cutoff"],
                observed_through=p["observed_through"],
                train_n=p["train_n"],
                train_positives=p["train_positives"],
                status=c["status"],
                reason=c["reason"],
                calibration_years=" ".join(map(str, c["years"])),
                calibration_n=c["n"],
                calibration_positives=c["positives"],
                undated=c["undated"],
                late=c["excluded"]["late"],
                coefficient=c["coefficient"],
                intercept=c["intercept"],
                threshold=c["threshold"],
                calibration_f2=historic.get("f2"),
                calibration_fpr=historic.get("fpr"),
                map_n=len(p["rows"]),
                test_n=test["n"],
                test_f2=test["f2"],
                test_fpr=test["fpr"],
            )
        )
    return rows


def bundle(crop: harvest.Crop) -> bytes:
    data = report(crop)
    out = BytesIO()
    with ZipFile(SNAPSHOT) as source, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for filename, digest in data["files"].items():
            payload = source.read(f"{crop}/{filename}")
            if hashlib.sha256(payload).hexdigest() != digest:
                raise ValueError(f"Fichier d’audit modifié {filename}.")
            save(archive, filename, payload)
        files = {
            "predictions": [row for p in data["periods"] for row in p["rows"]],
            "scores": scores(data),
            "thresholds": thresholds(data),
            "first_alerts": data["first_alerts"],
            "cumulative": [dict(month=s["month"], **s["early"]) for s in data["summary"]],
        }
        if data["pilot"]:
            files["pilot"] = [row for h in data["pilot"]["horizons"] for row in h["rows"]]
        for name, rows in files.items():
            if rows:
                save(archive, name + ".csv", training._csv(list(rows[0]), rows))
        save(
            archive,
            "LIRE.txt",
            (
                "Simulations historiques. Codes départementaux à lire comme du texte.\n"
                "Cible 1 si rendement ≤ 90 % de la moyenne des cinq années précédentes.\n"
                "raw et balanced sont les scores des forêts standard et pondérée.\n"
                "calibrated est le risque recalibré. alert est la décision au seuil historique.\n"
                "Une décision vide indique une abstention ou un historique insuffisant.\n"
                "Dans scores.csv, map traite les décisions disponibles pour le mois choisi.\n"
                "paired compare les quatre mois sur les mêmes cas. Une abstention ne produit\n"
                "aucune alerte. decided restreint ces cas aux décisions effectives du mois.\n"
                "without_year omet l’année indiquée sans réentraînement. pilot compare avec\n"
                "le modèle Sentinel-2 sur les cas communs si la culture est représentée.\n"
                "first_alerts et cumulative comptent chaque département-année une fois.\n"
                "Les taux sont des fractions. fpr = fp / (fp + tn). Le plafond de 20 %\n"
                "concerne les campagnes de réglage uniquement. Voir thresholds.csv.\n"
                "history.csv conserve les prévisions hors échantillon avant recalibrage.\n"
                "Sources et contrôles de publication dans sources.json et folds.json.\n"
                "Données révisées, dates inconnues admises, validité opérationnelle non établie.\n"
            ).encode(),
        )
    return out.getvalue()
