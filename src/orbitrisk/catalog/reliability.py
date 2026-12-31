"""Portable results of campaign and regional holdout tests. No fitting on request."""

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

SNAPSHOT = Path(__file__).with_name("reliability.zip")
Data = dict[str, Any]


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as source:
        body = source.read(f"{crop}.json")
    data: Data = json.loads(body)
    if data["crop"] != crop or data["schema"] != 1:
        raise ValueError("Édition des tests régionaux incompatible.")
    return dict(**data, version=hashlib.sha256(body).hexdigest())


def predictions(data: Data) -> list[Data]:
    """Keep the original units of the observations and signed probability contributions."""
    keys = [field["key"] for field in data["features"]]
    rows = []
    for period in data["periods"]:
        for r in period["rows"]:
            row = {k: r[k] for k in ("year", "month", "as_of", "department", "region")}
            row["region_name"] = data["regions"][r["region"]]
            row.update({k: v for k, v in r.items() if k not in ("x", "contributions")})
            row.update({"x_" + key: r["x"][key] for key in keys})
            row.update({"contribution_" + key: r["contributions"][key] for key in keys})
            rows.append(row)
    return rows


def scores(data: Data) -> list[Data]:
    """One row per method and slice of the same matched evaluation cohort."""
    rows = []
    for summary in data["summary"]:
        for scope, groups in (
            ("paired", {"all": summary["scores"]}),
            ("annual", summary["annual"]),
            ("regional", summary["regional"]),
            ("without_year", summary["without_year"]),
        ):
            for key, group in groups.items():
                for method, stats in group.items():
                    rows.append(
                        dict(
                            scope=scope,
                            month=summary["month"],
                            year=key if scope in ("annual", "without_year") else "all",
                            region=key if scope == "regional" else "all",
                            region_name=data["regions"][key] if scope == "regional" else "",
                            method=method,
                            **stats,
                        )
                    )
    return rows


README = """Simulations historiques d’une baisse de rendement départemental d’au moins 10 %
par rapport à la moyenne des cinq années précédentes. Les données ont pu être
révisées. Des dates de publication inconnues sont admises. La fiabilité sur une
campagne future reste à vérifier. Lire les codes géographiques comme du texte.

predictions.csv contient une ligne par département et date simulée.
actual indique la baisse constatée. national reprend la règle de la phase 28.
alert et strict excluent toute la région du département de l’apprentissage et
du réglage. Le plafond de fausses alertes parmi les non-baisses est fixé à 20 %
pour national et alert, à 10 % pour strict, uniquement sur les données de réglage.
Une décision vide signale une abstention. threshold et strict_threshold sont
les seuils appliqués au risque recalibré calibrated. Les taux sont des fractions.
observed_through est le dernier jour d’observation retenu. last_year est la
dernière campagne d’apprentissage. undated indique si au moins une des six
dates de publication de la cible est inconnue. calibration_undated compte
les cas concernés parmi les calibration_n observations de réglage.

Les colonnes x_ donnent les observations dans les unités de manifest.json.
La somme de base et des colonnes contribution_ reconstitue le score brut
balanced de la forêt pondérée hors région. Multiplier les contributions par
100 pour obtenir des points de pourcentage. Ces contributions décrivent les
calculs du modèle. Elles ne démontrent aucune relation de cause à effet.

scores.csv compare les trois règles sur les mêmes cas (paired=True).
Les abstentions comptent comme des absences de signal. scope distingue le
bilan par mois (paired), par campagne (annual), par région exclue (regional)
et le bilan sans l’année indiquée (without_year), sans réentraînement.
Les baisses sans décision (missed_while_abstaining) font partie des baisses
manquées (fn). fpr = fp / (fp + tn). Une métrique vide est indéfinie.

Les sources, apprentissages et calibrages sont détaillés dans sources.json,
folds.json, history.csv et calibration.json. Leurs empreintes figurent dans
manifest.json.
"""


def bundle(crop: harvest.Crop) -> bytes:
    data = report(crop)
    out = BytesIO()
    with ZipFile(SNAPSHOT) as source, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for name, digest in data["files"].items():
            payload = source.read(f"{crop}/{name}")
            if hashlib.sha256(payload).hexdigest() != digest:
                raise ValueError(f"Fichier d’audit modifié {name}.")
            save(archive, name, payload)
        for filename, rows in (
            ("predictions.csv", predictions(data)),
            ("scores.csv", scores(data)),
        ):
            save(archive, filename, training._csv(list(rows[0]), rows))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
