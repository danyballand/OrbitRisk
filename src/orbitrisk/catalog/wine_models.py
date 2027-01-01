"""Read-only, offline reports on wine alert thresholds and model comparisons."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, wine_calendar
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast
from orbitrisk.timeseries import wine_decisions as decisions

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("wine_models.zip")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition des seuils incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def predictions(data: Data) -> list[Data]:
    """Keep abstentions, unverifiable outcomes and membership of the common cohort."""
    rows = []
    for panel in decisions.PANELS:
        for case in decisions.cohorts(data["sites"], panel):
            base = {k: v for k, v in case.items() if k != "issues"}
            for i in case["issues"]:
                f = i[panel]
                rows.append(
                    dict(
                        **base,
                        panel=panel,
                        common=decisions.common(case, panel),
                        horizon=i["horizon"],
                        as_of=i["as_of"],
                        **{k: f[k] for k in ("reason", "train_n", "last_year")},
                        **{"p_" + m: (f["probabilities"] or {}).get(m) for m in decisions.METHODS},
                        **f["x"],
                    )
                )
    return rows


def effects(data: Data) -> list[Data]:
    rows = []
    for panel in decisions.PANELS:
        for case in decisions.cohorts(data["sites"], panel):
            for i in case["issues"]:
                f = i[panel]
                for model, groups in f["effects"].items():
                    for group, delta in groups.items():
                        score = f["probabilities"][model]
                        ref = f["reference"][group]
                        rows.append(
                            dict(
                                panel=panel,
                                department=case["department"],
                                year=case["year"],
                                as_of=i["as_of"],
                                model=model,
                                group=group,
                                probability=score,
                                replaced=score - delta,
                                effect=delta,
                                **{k: f["x"][k] for k in ref},
                                **{"reference_" + k: v for k, v in ref.items()},
                            )
                        )
    return rows


def tables(data: Data) -> dict[str, list[Data]]:
    scores = []
    curves: list[Data] = []
    importance: list[Data] = []
    for year, summary in ({"all": data["summary"]} | data["annual"]).items():
        for panel, scopes in summary.items():
            for scope, group in scopes.items():
                for stats in [*group["dates"], group["season"]]:
                    for method, measure in stats["methods"].items():
                        key = dict(
                            year=year,
                            panel=panel,
                            scope=scope,
                            horizon=stats["horizon"] or "season",
                            model=method,
                        )
                        counts = {k: v for k, v in stats.items() if k not in ("horizon", "methods")}
                        scores.append(
                            key
                            | counts
                            | {k: v for k, v in measure.items() if k not in ("curve", "importance")}
                        )
                        curves.extend(key | counts | entry for entry in measure["curve"])
                        importance.extend(
                            key | dict(group=name, n=stats["n"]) | values
                            for name, values in measure["importance"].items()
                        )
    return dict(scores=scores, thresholds=curves, importance=importance)


def calibration(data: Data) -> list[Data]:
    """Reliability by ten-point bin, including empty bins. No recalibration on test labels."""
    result = []
    for panel in decisions.PANELS:
        cases = list(decisions.cohorts(data["sites"], panel))
        for scope in ("all", "common"):
            eligible = [
                r
                for r in cases
                if r["actual"] is not None and (scope == "all" or decisions.common(r, panel))
            ]
            for i, h in enumerate(data["horizons"]):
                for model in decisions.METHODS:
                    bins: list[list[tuple[float, int]]] = [[] for _ in range(10)]
                    for r in eligible:
                        p = r["issues"][i][panel]["probabilities"]
                        if p is not None:
                            bins[min(9, int(10 * p[model]))].append((p[model], r["actual"]))
                    for b, values in enumerate(bins):
                        n = len(values)
                        positives = sum(y for _, y in values)
                        result.append(
                            dict(
                                panel=panel,
                                scope=scope,
                                horizon=h,
                                model=model,
                                lower=b / 10,
                                upper=(b + 1) / 10,
                                n=n,
                                positives=positives,
                                mean_probability=sum(v for v, _ in values) / n if n else None,
                                observed=positives / n if n else None,
                            )
                        )
    return result


def _layer(data: Data, raw: bytes) -> bytes:
    boundaries = {f["id"]: f["geometry"] for f in json.loads(raw)["features"]}
    forecasts = []
    for s in data["sites"]:
        for r in s["seasons"]:
            props = dict(
                department=s["code"],
                name=s["name"],
                year=r["year"],
                actual=r["actual"],
                change_pct=r["change_pct"],
            )
            for p in decisions.PANELS:
                props[p + "_common"] = decisions.common(r, p)
                for i in r["issues"]:
                    for m in decisions.METHODS:
                        props[f"{p}_{m}_{i['horizon']:02d}"] = (i[p]["probabilities"] or {}).get(m)
            forecasts.append(props)
    return coverage._layer(forecasts, "department", boundaries)


README = """OrbitRisk · Seuils et modèles de prévision viticole · 2021–2025

Lire les codes de département, de région et de station comme du texte.
La cible actual vaut 1 pour une baisse de rendement départemental par hectare
d’au moins 10 % par rapport à la moyenne des cinq campagnes précédentes.
Une case vide signale une valeur manquante ou un calcul non défini.

Les volets weather (météo nationale) et satellite (météo et vignes) sont
entraînés séparément. La disponibilité historique de la version des parcelles
N−2 reste inconnue. Le second volet est rétrospectif. Les données vont de
mars à la fin du mois M−2. Les récoltes d’apprentissage ont au moins deux
ans de retard et toute la région cible est exclue.

predictions.csv contient une ligne par département, campagne, volet et
échéance. Les probabilités p_ sont entre 0 et 1. Les champs frequency, logit,
forest et boost désignent la fréquence des baisses dans l’apprentissage,
la régression logistique, la forêt aléatoire et le gradient boosting.
predictions.geojson regroupe les deux volets par département et année,
avec une colonne par modèle et date, par exemple weather_logit_05 pour mai.

scores.csv et thresholds.csv distinguent les bilans par campagne et toutes
années réunies. La portée all considère les cas disponibles, common exige
les quatre prévisions et un résultat vérifiable. season compte chaque récolte
une seule fois dès qu’au moins une prévision atteint threshold / 100.
tp et fp sont les détections et fausses alertes, fn et tn les baisses manquées
et absences de baisse sans alerte. Les alertes invérifiables restent à part.
Le rappel vaut tp / (tp + fn) et la précision tp / (tp + fp).
Le score de Brier est meilleur près de zéro. station_brier donne le même poids
aux couples station et année. auc compare le classement des cas. within_year_auc
ne compare que les paires de la même campagne. Une AUC de 0,5 correspond
au hasard. Aucun score probabiliste ne porte sur un maximum saisonnier.
calibration.csv compare les probabilités aux fréquences observées par tranches
de 10 points, borne haute exclue sauf à 100 %.

effects.csv donne la variation de probabilité du modèle complet par rapport
au remplacement d’un groupe par ses médianes d’apprentissage. Multiplier
effect par 100 pour lire des points de pourcentage. importance.csv résume
l’effet absolu moyen et le gain de Brier apporté par les valeurs mesurées.
Les bornes retirent une campagne à la fois, sans réentraînement. Les effets
ne sont ni additifs ni causaux. Le balayage des seuils reste exploratoire.

Les fichiers *_folds.json contiennent les exemples, les dates de disponibilité
et les régions exclues de chaque ajustement. models.json documente les
paramètres et empreintes. manifest.json fournit les résultats et empreintes
des fichiers d’audit. Les sources détaillées figurent dans le bilan Échéances
de même empreinte calendar_sha256. Données Copernicus Sentinel modifiées,
RPG IGN / ASP, Météo-France SYNOP, NOAA ISD, Etalab et Douanes.
"""


def bundle() -> bytes:
    data = report()
    if data["calendar_sha256"] != wine_calendar.report()["version"]:
        raise ValueError("Édition des échéances incompatible.")
    out = BytesIO()
    with (
        ZipFile(SNAPSHOT) as src,
        ZipFile(wine_calendar.SNAPSHOT) as calendar,
        ZipFile(coverage.SNAPSHOT) as network,
        ZipFile(out, "w") as archive,
    ):
        save(archive, "manifest.json", forecast._json(data))
        for key, digest in data["files"].items():
            origin = (
                calendar
                if key.endswith("_folds.json")
                else network
                if key == "boundaries.geojson"
                else src
            )
            body = fields._verified(origin, key, digest)
            save(archive, key, body)
            if key == "boundaries.geojson":
                save(archive, "predictions.geojson", _layer(data, body))
        for name, rows in tables(data).items():
            save(archive, name + ".csv", csv_table(rows))
        for f in (predictions, calibration, effects):
            save(archive, f.__name__ + ".csv", csv_table(f(data)))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
