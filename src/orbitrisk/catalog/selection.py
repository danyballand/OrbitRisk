"""Read and export the frozen selection replay without fitting models."""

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

SNAPSHOT = Path(__file__).with_name("selection.zip")
Data = dict[str, Any]


@lru_cache(maxsize=5)
def report(crop: harvest.Crop) -> Data:
    with ZipFile(SNAPSHOT) as source:
        body = source.read(f"{crop}.json")
    data: Data = json.loads(body)
    if data["crop"] != crop or data["schema"] != 1:
        raise ValueError("Édition des sélections de modèles incompatible.")
    return data | {"version": hashlib.sha256(body).hexdigest()}


def _context(data: Data, panel: Data, period: Data, region: str) -> Data:
    return dict(
        panel=panel["key"],
        year=period["year"],
        month=period["month"],
        region=region,
        region_name=data["regions"][region],
        observed_through=period["observed_through"],
    )


def predictions(data: Data) -> list[Data]:
    """Leave probability and alert empty when the regional decision is to abstain."""
    rows = []
    for panel in data["panels"]:
        for period in panel["periods"]:
            for prediction in period["rows"]:
                code = prediction["region"]
                decision = period["decisions"][code]
                row = _context(data, panel, period, code)
                row.update(prediction)
                row.update(status=decision["status"], candidate=decision["candidate"])
                rows.append(row)
    return rows


def campaigns(data: Data) -> list[Data]:
    """Count each harvest only once, keeping the date of the first forecast and alert."""
    cases: dict[tuple[str, str, int], Data] = {}
    for panel in data["panels"]:
        for period in sorted(panel["periods"], key=lambda p: (p["year"], p["month"])):
            date = f"{period['year']}-{period['month']:02d}-01"
            for row in period["rows"]:
                code = row["department"]
                key = (panel["key"], code, period["year"])
                case = cases.setdefault(
                    key,
                    dict(
                        crop=data["crop"],
                        panel=panel["key"],
                        region=row["region"],
                        department=code,
                        year=period["year"],
                        actual=row["actual"],
                        change_pct=row["change_pct"],
                        available=0,
                        issued=0,
                        first_available=date,
                        first_issued=None,
                        first_alert=None,
                    ),
                )
                if (case["actual"], case["change_pct"]) != (row["actual"], row["change_pct"]):
                    raise ValueError("Récolte incohérente entre échéances.")
                case["available"] += 1
                if row["probability"] is not None:
                    case["issued"] += 1
                    case["first_issued"] = case["first_issued"] or date
                    if row["alert"]:
                        case["first_alert"] = case["first_alert"] or date
    return list(cases.values())


def decisions(data: Data) -> list[Data]:
    """Record every regional choice, including cases with no ranking."""
    rows = []
    for panel in data["panels"]:
        for period in panel["periods"]:
            for code, decision in period["decisions"].items():
                row = _context(data, panel, period, code)
                row.update(
                    {k: v for k, v in decision.items() if k not in ("ranking", "rank_years")}
                )
                row["rank_years"] = " ".join(map(str, decision["rank_years"]))
                rows.append(row)
    return rows


def rankings(data: Data) -> list[Data]:
    """Retain the order established before the confirmation campaign was scored."""
    rows = []
    for panel in data["panels"]:
        for period in panel["periods"]:
            for code, decision in period["decisions"].items():
                context = _context(data, panel, period, code)
                for rank, metrics in enumerate(decision["ranking"], 1):
                    rows.append(dict(**context, rank=rank, **metrics))
    return rows


def scores(data: Data) -> list[Data]:
    """Keep the complete cohort and its time and location slices distinguishable."""
    rows = []
    for panel in data["panels"]:
        for summary in panel["summary"]:
            for scope, groups in (
                ("paired", {"all": summary["scores"]}),
                ("annual", summary["annual"]),
                ("regional", summary["regional"]),
                ("without_year", summary["without_year"]),
            ):
                for key, stats in groups.items():
                    region = key if scope == "regional" else "all"
                    rows.append(
                        dict(
                            panel=panel["key"],
                            scope=scope,
                            month=summary["month"],
                            year=key if scope in ("annual", "without_year") else "all",
                            region=region,
                            region_name=data["regions"].get(region, ""),
                            **stats,
                        )
                    )
    return rows


README = """Sélection de modèles de baisse du rendement départemental d’au moins 10 %
par rapport à la moyenne des cinq campagnes précédentes. Ces simulations
historiques utilisent des données révisables, parfois sans date de publication.
Leur fiabilité sur une campagne future reste à établir. Lire les codes
géographiques comme du texte. Les taux et probabilités sont des fractions.

Les clés communes sont le panel (country pour les départements, pilot pour
les sites sur parcelles), la campagne year, le mois simulé month et le code
de région region. La région testée est exclue de l’apprentissage, du classement
et du contrôle. Ces étapes s’arrêtent au plus tard en N−2. Les deux panels
peuvent porter sur des lieux et des années différents.

decisions.csv indique le choix ou le motif d’abstention par région. Le
classement utilise les campagnes rank_years. La dernière campagne de validation
check_year est réservée au contrôle du candidat. Les champs rank_frequency
et check_frequency donnent le score de Brier de la fréquence historique sur
ces deux échantillons. undated compte les cas retenus dont une date de
publication au moins est inconnue. late compte les cas écartés pour
publication tardive. issued indique une prévision émise,
insufficient un historique insuffisant, weak un gain insuffisant et
unconfirmed une absence de confirmation indépendante.

Il faut au moins deux campagnes de classement et vingt cas, dont trois
baisses et trois non-baisses au minimum. Le premier modèle doit devancer
la fréquence sur l’ensemble de ces cas et sur au moins la moitié des
campagnes. Il doit aussi la devancer sur la campagne de contrôle, avec au
moins cinq cas. En cas d’échec, aucun autre candidat n’est essayé.

rankings.csv détaille les candidats avant contrôle. Le meilleur score de
Brier est le plus faible. Un gain positif indique une erreur plus faible que
celle de la fréquence historique. wins compte les campagnes de classement
améliorées. forest désigne la forêt aléatoire et logit la régression
logistique. Dans country, base combine météo et végétation MODIS. anomaly,
water et events ajoutent les anomalies MODIS, l’eau du sol ou les extrêmes
météo. full combine les trois ajouts. Dans pilot, parcel ajoute les mesures
Sentinel-2 de la culture au modèle full réentraîné sur les mêmes sites.

predictions.csv donne les observations et décisions par département. actual
vaut 1 en cas de baisse. Une probabilité probability et une décision alert
vides indiquent une abstention. frequency donne la fréquence d’apprentissage,
base la prévision de la forêt de référence et unfiltered celle du candidat
avant les contrôles. Un candidat peut être classé sans être retenu.

campaigns.csv conserve une ligne par département, campagne et panel.
available compte les dates évaluables, issued les prévisions émises.
first_available, first_issued et first_alert donnent la première date
évaluable, la première prévision et la première alerte. Une cellule vide
signifie que le cas ne s’est jamais présenté. La date simulée peut être
postérieure à la récolte.

scores.csv présente le bilan de chaque mois (paired), par campagne (annual),
par région (regional) ou sans la campagne indiquée (without_year). Ces bilans
conservent les prévisions d’origine. coverage rapporte les prévisions émises
au total des cas. Le rappel au seuil de 50 % inclut les baisses sans décision
parmi les baisses manquées. missed_abstaining compte ces dernières.

brier et frequency_brier comparent les prévisions émises et la fréquence sur
ces mêmes cas. Sur tous les cas, combined_brier remplace les abstentions par
la fréquence pour l’évaluation uniquement. overall_frequency et base_brier
donnent les scores de la fréquence et de la forêt de référence. unfiltered_brier
utilise le candidat avant contrôle, ou la fréquence si aucun n’est disponible.
Un indicateur indéfini reste vide.

Le fichier manifest.json contient les résultats et les empreintes des fichiers
d’audit. history.json documente les simulations de validation, folds.json les
partitions d’apprentissage et de test, et sources.json les sources utilisées.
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
            ("campaigns.csv", campaigns(data)),
            ("decisions.csv", decisions(data)),
            ("rankings.csv", rankings(data)),
            ("scores.csv", scores(data)),
        ):
            save(archive, filename, csv_table(rows))
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()
