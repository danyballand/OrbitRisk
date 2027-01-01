"""Portable station comparison, lazily read parcel maps and audit tables."""

import hashlib
import json
from datetime import date, timedelta
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    fields,
    frost_extra,
    frost_parcels,
    frost_stations,
    wine_calendar,
    wine_frost,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import forecast

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("wine_stations.zip")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if data["schema"] != 1 or data["crop"] != "wine":
        raise ValueError("Édition des stations incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def pair(identifier: str) -> bytes:
    name = f"pairs/{identifier}.json"
    digest = report()["files"].get(name)
    if digest is None:
        raise KeyError(identifier)
    with ZipFile(SNAPSHOT) as z:
        return fields._verified(z, name, digest)


def _tables(data: Data, z: ZipFile) -> None:
    shots: list[Data] = []
    contrasts = []
    windows, matches, forecasts, temperatures = [], [], [], []
    for site in data["sites"]:
        for r in site["seasons"]:
            base = dict(department=site["code"], region=site["region"], year=r["year"])
            for variant, panels in r["predictions"].items():
                for panel, p in panels.items():
                    if p is not None:
                        forecasts.append(
                            base
                            | dict(
                                panel=panel,
                                variant=variant,
                                actual=r["actual"],
                                change_pct=r["change_pct"],
                            )
                            | p
                        )
            for w in r["windows"]:
                key = base | dict(position=w["position"])
                synop, local = w["synop"], w["local"]
                windows.append(
                    key
                    | dict(
                        lon=w["lon"],
                        lat=w["lat"],
                        mask_year=r["mask_year"],
                        pixels=w["pixels"],
                        synop_id=synop["id"],
                        synop_name=synop["name"],
                        synop_km=synop["distance_km"],
                        incomplete_synop=" ".join(map(str, synop["missing_months"])),
                        frost_synop=" ".join(synop["frost_dates"]),
                        local_id=local["id"] if local else None,
                        local_name=local["name"] if local else None,
                        local_km=local["distance_km"] if local else None,
                        incomplete_local=" ".join(map(str, local["missing_months"]))
                        if local
                        else None,
                        frost_local=" ".join(local["frost_dates"]) if local else None,
                        shots=sum(not s["extra"] for s in w["shots"]),
                        extra=sum(s["extra"] for s in w["shots"]),
                        **{v: len(pairs) for v, pairs in w["pairs"].items()},
                    )
                )
                for i in range(122):
                    day = date(r["year"], 3, 1) + timedelta(days=i)
                    iso = day.isoformat()
                    temperatures.append(
                        key
                        | dict(
                            date=iso,
                            synop_id=synop["id"],
                            synop_frost=None
                            if day.month in synop["missing_months"]
                            else int(iso in synop["frost_dates"]),
                            local_id=local["id"] if local else None,
                            minimum_c=local["minima"].get(iso) if local else None,
                            local_frost=None
                            if not local or day.month in local["missing_months"]
                            else int(iso in local["frost_dates"]),
                        )
                    )
                for source, events in w["contrasts"].items():
                    for event in events:
                        contrasts.append(
                            key
                            | dict(
                                source=source,
                                **{
                                    k: event[k]
                                    for k in ("start", "end", "initial", "enriched", "common")
                                },
                                **{
                                    f"{index}_{v}": event[index][v] if event[index] else None
                                    for index in ("ndvi", "ndmi")
                                    for v in ("initial", "enriched")
                                },
                            )
                        )
                shots.extend(key | s for s in w["shots"])
                for variant, pairs in w["pairs"].items():
                    for p in pairs:
                        matches.append(
                            key
                            | dict(
                                variant=variant,
                                pair=p["id"],
                                before=p["before"],
                                after=p["after"],
                                extra=p["extra"],
                                timely=p["timely"],
                                matched=p["matched"],
                                coverage_pct=p["coverage_pct"],
                                frost_dates=" ".join(p["frost_dates"]),
                            )
                            | wine_frost._metrics(p)
                        )
    for name, rows in (
        ("windows", windows),
        ("temperatures", temperatures),
        ("shots", shots),
        ("matches", matches),
        ("contrasts", contrasts),
        ("forecasts", forecasts),
    ):
        save(z, name + ".csv", csv_table(rows))


def _maps(data: Data, src: ZipFile, out: ZipFile) -> None:
    features: list[Data] = []
    parcels: list[Data] = []
    for name, digest in data["files"].items():
        body = fields._verified(src, name, digest)
        save(out, name, body)
        if not name.startswith("pairs/"):
            continue
        p = json.loads(body)
        props = {k: p[k] for k in ("department", "year", "position", "mask_year", "extra")}
        props.update(pair=p["id"], before=p["before"]["date"], after=p["after"]["date"])
        for parcel in p["parcels"]:
            parcels.append(
                props
                | dict(parcel_id=parcel["id"], label=parcel["label"])
                | wine_frost._coverage(parcel)
            )
        wine_frost._spatial(out, p, props, features)
    save(out, "parcels.csv", csv_table(parcels))
    save(
        out,
        "parcel_cells.geojson",
        forecast._json(dict(type="FeatureCollection", features=features)),
    )


README = """OrbitRisk · Postes de proximité et nouvelles observations Sentinel-2 · 2018–2025

Les codes géographiques, les stations et les parcelles sont des identifiants texte.
Chaque ligne de windows.csv représente une fenêtre de vigne de 2,56 km de côté
pour une campagne. Les fenêtres sont fixes et ne couvrent pas tout le département.
Les distances géodésiques sont mesurées depuis leur centre.

temperatures.csv contient les minima quotidiens TN des stations locales et les
jours de gel signalés par chaque source. Le gel correspond à une température
strictement négative. Les lectures SYNOP toutes les trois heures en UTC peuvent
manquer un minimum entre deux mesures. La journée climatologique de Météo-France
peut aussi différer du jour UTC. Une case vide indique une observation ou un
mois insuffisamment renseigné. Aucun chiffre ne mesure le gel sur les ceps.

shots.csv recense les observations par fenêtre et par date. extra distingue les
ajouts, available la dernière date des versions STAC et des quatre bandes.
Dans matches.csv, base correspond aux données de la phase 42, dense ajoute
les images, near change la station et combined change les deux. Les mêmes
photographies peuvent servir à plusieurs variantes. Ne pas additionner ces
lignes. Les paires sont choisies en priorité pour leur proximité avec le gel
en station, à 21 jours maximum de chaque côté. Le champ timely s'applique à
la paire affichée et aux éditions SYNOP et satellite. Pour le test daté,
le filtrage précède le choix et peut donner une autre paire. Les champs
timely_ids du manifeste donnent les identifiants à l'échéance pour chaque
fenêtre. fits.json conserve les clés de toutes les prises réellement utilisées.

contrasts.csv donne les paires avant et après ajout des images pour chaque
épisode de chaque fenêtre et pour chacune des deux sources météo. Les variations
sont recalculées sur les mêmes cellules claires dans les quatre images.
Il faut au moins 25 cellules et 60 % des cellules de vigne de la fenêtre.
Un même couple d’images peut encadrer plusieurs épisodes de gel.

parcels.csv et parcel_cells.geojson contiennent les cellules communes
des parcelles observables, sans valeur cadastrale. Les GeoTIFF UTM de 20 m
donnent avant, après et variation du NDVI puis du NDMI, au facteur 0,01.
La bande 7 donne le numéro label à joindre avec pair. La valeur 0 indique
une cellule sans parcelle sélectionnable et −32768 une cellule non exploitable.
Les JSON de pairs/ décrivent la comparaison optique, avec des métadonnées
météo SYNOP. Pour les jours de gel de chaque variante consulter matches.csv.

forecasts.csv contient les prévisions départementales au 1er août. Les
modèles visent une baisse de rendement d'au moins 10 % par rapport aux cinq
années précédentes. Les minima quotidiens révisés ne servent qu'au volet
rétrospectif. La date de publication du RPG N−2 reste incertaine. Les
effectifs sont trop faibles pour valider un gain. Un score de Brier plus
faible indique une erreur quadratique moindre sur les cas testés.

manifest.json décrit les indicateurs, les données et leurs empreintes.
Les archives sources incluses sont dans inputs/. Origines Météo-France
(SYNOP et données quotidiennes), NOAA ISD, IGN / ASP (RPG), Douanes,
Copernicus Sentinel-2 L2A modifié via Earth Search.
"""


@lru_cache(maxsize=1)
def _export(version: str) -> bytes:
    data = report()
    out = BytesIO()
    with ZipFile(SNAPSHOT) as src, ZipFile(out, "w") as archive:
        save(archive, "manifest.json", forecast._json(data))
        for module in (frost_stations, frost_extra, frost_parcels, wine_calendar, wine_frost):
            name = module.SNAPSHOT.name
            raw = module.SNAPSHOT.read_bytes()
            if hashlib.sha256(raw).hexdigest() != data["inputs"][name]:
                raise ValueError(f"Édition des données sources incompatible · {name}.")
            save(archive, "inputs/" + name, raw)
        _tables(data, archive)
        _maps(data, src, archive)
        save(archive, "LIRE.txt", README.encode())
    return out.getvalue()


def bundle() -> bytes:
    return _export(report()["version"])
