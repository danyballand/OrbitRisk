"""Read and export signal experiments from a frozen archive without model fitting."""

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

SNAPSHOT = Path(__file__).with_name("signals.zip")
Data = dict[str, Any]


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as source:
        body = source.read(f"{crop}.json")
    data: Data = json.loads(body)
    if data["crop"] != crop or data["schema"] != 1:
        raise ValueError("Édition des comparaisons de signaux incompatible.")
    return dict(**data, version=hashlib.sha256(body).hexdigest())


def predictions(data: Data) -> list[Data]:
    """Keep predictions side by side for one department, panel and issue date."""
    rows = []
    for panel in data["panels"]:
        for period in panel["periods"]:
            for r in period["rows"]:
                row = dict(
                    panel=panel["key"],
                    year=period["year"],
                    month=period["month"],
                    observed_through=period["observed_through"],
                    department=r["department"],
                    region=r["region"],
                    region_name=data["regions"][r["region"]],
                )
                row.update({k: v for k, v in r.items() if k not in ("x", "predictions")})
                row.update({"x_" + key: value for key, value in r["x"].items()})
                for algorithm, values in r["predictions"].items():
                    for method in panel["methods"]:
                        row[f"p_{algorithm}_{method}"] = values[method]
                rows.append(row)
    return rows


def scores(data: Data) -> list[Data]:
    """Compare methods only inside the same panel and assessment period."""
    rows: list[Data] = []
    for panel in data["panels"]:
        for summary in panel["summary"]:
            for scope, groups in (
                ("paired", {"all": summary["scores"]}),
                ("annual", summary["annual"]),
                ("regional", summary["regional"]),
                ("without_year", summary["without_year"]),
            ):
                stability = summary["stability"] if scope == "paired" else {}
                for key, group in groups.items():
                    region = key if scope == "regional" else "all"
                    context = dict(
                        panel=panel["key"],
                        scope=scope,
                        month=summary["month"],
                        year=key if scope in ("annual", "without_year") else "all",
                        region=region,
                        region_name=data["regions"].get(region, ""),
                    )
                    rows.extend(
                        dict(
                            **context,
                            algorithm=algorithm,
                            method=method,
                            **stats,
                            **stability.get(algorithm, {}).get(method, {}),
                        )
                        for algorithm, values in group.items()
                        for method, stats in values.items()
                    )
    return rows


def csv_table(rows: list[Data]) -> bytes:
    # A pilot-only sensor or method may appear long after the first row.
    columns = dict.fromkeys(k for row in rows for k in row)
    return training._csv(list(columns), rows)


README = """Simulations historiques d’une baisse de rendement départemental d’au moins
10 % par rapport à la moyenne des cinq campagnes précédentes. La région testée
est exclue de l’apprentissage, qui s’arrête au plus tard en N−2. Les données
peuvent avoir été révisées et certaines dates de publication restent inconnues.
Lire les codes départementaux et régionaux comme du texte.

predictions.csv donne les observations x_ et les scores bruts p_ par panel,
département et date. actual vaut 1 en cas de baisse. frequency est la fréquence
en apprentissage. forest désigne la forêt aléatoire et logit la régression
logistique. observed_through marque le dernier jour de mesure retenu. train_n
et last_year donnent l’effectif et la dernière année d’apprentissage. Les
unités et la composition des méthodes figurent dans manifest.json. ndvi_years
liste les années retenues pour les écarts de végétation du même mois.

Dans country, base combine météo et végétation MODIS. anomaly, water et events
ajoutent respectivement les anomalies locales, l’eau du sol et les extrêmes
météorologiques à cette base. full regroupe tous ces signaux. lat et lon
localisent le point NASA POWER retenu pour le département. Les mesures de
cette maille peuvent être éloignées des conditions d’une parcelle.

Dans pilot, si disponible, la référence full est comparée à parcel qui ajoute
les indices Sentinel-2 sur parcelles. La cible reste le rendement départemental.
Les sites et les dates admissibles diffèrent entre les deux panels. Les
colonnes non applicables restent vides.

scores.csv compare les méthodes sur les mêmes cas au sein de chaque panel et
de chaque mois. scope distingue le bilan global (paired), une campagne
(annual), une région (regional) ou le bilan sans la campagne indiquée
(without_year). Ces bilans utilisent les mêmes prévisions sans réentraînement.
Le score de Brier est l’erreur quadratique moyenne des probabilités. Un gain
positif indique une réduction de cette erreur par rapport à la référence du
même panel et du même algorithme. Les effectifs tp, fp, tn et fn utilisent
un seuil fixe de 50 %. Les taux sont des fractions. Une métrique indéfinie
reste vide.

Sur les lignes paired des méthodes enrichies, years_better et regions_better
comptent les campagnes et régions avec un gain strictement positif. Les bornes
min_without_year et max_without_year indiquent la plage des gains après
retrait d’une campagne à tour de rôle.

Voir sources.json pour les sources et folds.json pour les apprentissages.
Leurs empreintes figurent dans manifest.json.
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
            save(archive, filename, csv_table(rows))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
