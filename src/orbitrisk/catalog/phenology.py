"""Read and export the frozen crop calendar backtests without fitting models."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import harvest
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast

SNAPSHOT = Path(__file__).with_name("phenology.zip")
Data = dict[str, Any]


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as source:
        body = source.read(f"{crop}.json")
    data: Data = json.loads(body)
    if data["crop"] != crop or data["schema"] != 1:
        raise ValueError("Édition des calendriers agricoles incompatible.")
    return data | {"version": hashlib.sha256(body).hexdigest()}


def predictions(data: Data) -> list[Data]:
    """Align the same case across models, distinguishing probability and priority."""
    rows: list[Data] = []
    for period in data["periods"]:
        for r in period["rows"]:
            row = {
                k: v for k, v in r.items() if k not in ("series", "x", "predictions", "selected")
            }
            row.update(
                crop=data["crop"],
                region_name=data["regions"][r["region"]],
                observed_through=period["observed_through"],
                budget=period["budget"],
            )
            for field, prefix in (("x", "x"), ("predictions", "p"), ("selected", "selected")):
                row.update({f"{prefix}_{name}": v for name, v in r[field].items()})
            rows.append(row)
    return rows


def trajectories(data: Data) -> list[Data]:
    """Keep the observation month separate from the forecast month."""
    return [
        dict(
            crop=data["crop"],
            id=row["id"],
            department=row["department"],
            region=row["region"],
            year=row["year"],
            forecast_month=row["month"],
            **point,
        )
        for period in data["periods"]
        for row in period["rows"]
        for point in row["series"]
    ]


def campaigns(data: Data) -> list[Data]:
    """Deduplicate repeated attention to the same harvest and preserve the first date."""
    cases: dict[tuple[str, int], Data] = {}
    for period in sorted(data["periods"], key=lambda p: (p["year"], p["month"])):
        issued = f"{period['year']}-{period['month']:02d}-01"
        for row in period["rows"]:
            key = row["department"], row["year"]
            if key not in cases:
                cases[key] = dict(
                    crop=data["crop"],
                    region=row["region"],
                    department=row["department"],
                    year=row["year"],
                    actual=row["actual"],
                    change_pct=row["change_pct"],
                    first_available=issued,
                    available=0,
                    **{f"first_{name}": None for name in row["selected"]},
                )
            case = cases[key]
            if (case["actual"], case["change_pct"]) != (row["actual"], row["change_pct"]):
                raise ValueError("Récolte incohérente entre échéances.")
            case["available"] += 1
            for name, selected in row["selected"].items():
                if selected and case[f"first_{name}"] is None:
                    case[f"first_{name}"] = issued
    return list(cases.values())


def scores(data: Data) -> list[Data]:
    """Report each monthly comparison with the scope used to compute it."""
    rows: list[Data] = []
    for s in data["summary"]:
        for scope, groups in (
            ("paired", {"all": s["scores"]}),
            ("recent", {"2022-2025": s["recent"]}),
            ("annual", s["annual"]),
            ("regional", s["regional"]),
        ):
            for key, stats in groups.items():
                region = key if scope == "regional" else "all"
                for method, metrics in stats["methods"].items():
                    rows.append(
                        dict(
                            crop=data["crop"],
                            scope=scope,
                            month=s["month"],
                            year=key if scope in ("annual", "recent") else "all",
                            region=region,
                            region_name=data["regions"].get(region, ""),
                            n=stats["n"],
                            positives=stats["positives"],
                            frequency_brier=stats["frequency_brier"],
                            method=method,
                            **metrics,
                        )
                    )
    return rows


README = """Calendriers agricoles et suivi des baisses de rendement départemental.
Une baisse correspond à une perte d’au moins 10 % par rapport à la moyenne
des cinq campagnes précédentes. Les simulations excluent la région évaluée
de l’apprentissage et utilisent les récoltes jusqu’en N−2. Les séries
d’environnement s’arrêtent à la fin du mois M−2. Des révisions et des dates
de publication inconnues limitent la reconstitution de l’information passée.
Les fenêtres sont indicatives. Les stades de la culture et la date réelle
de récolte varient localement. Un signal en août peut arriver après la récolte.

Importer les codes de département et de région comme texte. Les taux et les
probabilités sont des fractions. Une valeur absente reste vide. Les quatre
méthodes sont base (météo et MODIS), calendar (calendrier climatique sans
NDVI), trajectory (calendrier et trajectoire MODIS) et blend (25 % de
trajectory et 75 % de la fréquence historique de baisse de l’apprentissage).

predictions.csv contient une ligne par département, campagne et date simulée.
actual vaut 1 en cas de baisse. Les colonnes x_ donnent les mesures du modèle,
p_ les scores de risque bruts et selected_ les priorités de surveillance.
À chaque date, chaque méthode retient les 10 % de départements évaluables
aux scores les plus élevés par culture et campagne, arrondis au supérieur
(budget). En cas d’égalité, le code départemental tranche par ordre croissant.
Les variables x_early_ indiquent les écarts avant le début de la fenêtre.
Pendant celle-ci, x_heat mesure les degrés-jours cumulés à la température
de base indiquée dans calendar.base_c. Les écarts x_heat_anomaly (°C·j),
x_rain_anomaly, x_water_anomaly, x_deficit_anomaly (mm) et x_frost_anomaly
(jours) concernent la fenêtre déjà écoulée. Avant son ouverture, ils restent
vides. La référence climatique utilise les campagnes passées disponibles
depuis 2009, au moins cinq. x_climate_years donne leur nombre.

trajectories.csv détaille les observations mensuelles de végétation MODIS.
forecast_month indique le mois de simulation et month le mois observé.
ndvi est la mesure départementale, normal la moyenne historique du même mois,
years le nombre d’années de référence et active l’appartenance à la fenêtre.
La référence requiert au moins trois mesures valides entre 2009 et N−1.
Les variables x_ndvi_level, x_ndvi_mean, x_ndvi_slope et x_ndvi_min résument
les écarts mensuels de NDVI (dernier, moyen, pente par mois, minimum) en
incluant jusqu’à deux mois avant la fenêtre, ou les données d’hiver
si la fenêtre n’a pas débuté. Le NDVI mesure la végétation de plusieurs
types d’occupation du sol.

campaigns.csv conserve une ligne par culture, département et campagne.
available compte les échéances évaluables, first_available indique la première
et first_ donne la date de première mise sous surveillance par méthode.

scores.csv détaille chaque comparaison à une date donnée sur toutes les
campagnes (paired), sur les années 2022–2025 (recent), par année (annual)
ou par région (regional). Les sous-ensembles conservent les priorités établies
au niveau national. Sur n cas, positives compte les baisses, selected les
priorités, tp les baisses ciblées, fp les fausses alertes et fn les baisses
manquées. expected est le nombre moyen de baisses ciblées pour un tirage
aléatoire dans le périmètre, en gardant les effectifs surveillés de chaque
année. Le Brier mesure l’erreur quadratique moyenne des
probabilités. Une valeur plus faible indique une erreur plus faible.
frequency_brier donne le même score pour la fréquence historique.

manifest.json décrit les résultats et les empreintes des fichiers d’audit.
folds.json documente l’apprentissage et le test. sources.json identifie les
données utilisées.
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
            ("trajectories.csv", trajectories(data)),
            ("campaigns.csv", campaigns(data)),
            ("scores.csv", scores(data)),
        ):
            save(archive, filename, csv_table(rows))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
