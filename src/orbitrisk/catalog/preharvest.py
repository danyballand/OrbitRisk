"""Dated SYNOP and fixed-window Sentinel-2 inputs for pre-harvest wine yields."""

import argparse
import base64
import hashlib
import io
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import fields, frost_extra, harvest, risk_weather, spring, wine_risks
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.season import Index
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import dated
from orbitrisk.timeseries import preharvest as model
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]


INDICES: tuple[Index, ...] = ("ndvi", "ndmi")


class Archive:
    def __init__(self) -> None:
        w = wine_risks.report()
        s = spring.report("wine")
        with ZipFile(spring.SNAPSHOT) as z:
            sources, sites = [
                json.loads(fields._verified(z, k, s["files"][k]))
                for k in ("sources.json", "observations.json")
            ]
        snapshot, digest = harvest.load()
        if (
            digest != sources["harvest_sha256"]
            or hashlib.sha256(risk_weather.SNAPSHOT.read_bytes()).hexdigest()
            != w["files"]["risk_weather.zip"]
        ):
            raise ValueError("Versions de récoltes ou de stations incompatibles.")
        self.versions = sources["harvest"]
        self.images = sources["images"]
        self.sites = {
            r["code"]: {
                k: r[k]
                for k in (
                    "code",
                    "region",
                    "name",
                    "station",
                    "station_name",
                    "distance_km",
                    "lat",
                    "lon",
                )
            }
            for r in w["sites"]
        }
        self.squares = {site["code"]: site["name"] for site in sites}
        self.shots: dict[tuple[str, int, int], list[Data]] = {}
        for site in sites:
            code = site["code"]
            for season in site["seasons"]:
                for m in season["months"]:
                    for shot in m["shots"]:
                        if shot["scene_id"]:
                            proof = self.images[shot["scene_id"]]
                            frost_extra._validate(shot["scene_id"], proof)
                            if any(proof[k] != shot[k] for k in ("available", "date")):
                                raise ValueError("Édition Sentinel-2 incohérente.")
                    self.shots[code, season["year"], m["month"]] = m["shots"]
        self.yields: dict[str, dict[int, Data]] = {c: {} for c in self.sites}
        for r in snapshot.records:
            if r.crop == "wine" and r.department in self.sites:
                self.yields[r.department][r.year] = dict(
                    year=r.year,
                    value=r.yield_ha,
                    area=r.area,
                    available=self.versions[r.source]["available"],
                    source=r.source,
                )
        self.editions = dict(
            harvest=digest,
            spring=s["version"],
            network=w["version"],
            weather=risk_weather.report()["version"],
        )
        self.cache: dict[tuple[str, int, int], Data] = {}

    def raw(self, code: str, year: int, month: int) -> Data:
        station = self.sites[code]["station"]
        key = station, year, month
        if key not in self.cache:
            self.cache[key] = risk_weather.project(*key)
        return self.cache[key]

    def read(self, code: str, year: int, cutoff: date, provided: Data | None = None) -> Data:
        site = self.sites[code]
        if provided is None:
            raw = self.raw(code, year, cutoff.month)
            shots = self.shots.get((code, year, cutoff.month - 2), [])
        else:
            raw = provided["weather"]
            shots = provided["shots"]
            if (
                raw["station"] != site["station"]
                or raw["year"] != cutoff.year
                or (shots and code not in self.squares)
            ):
                raise ValueError("Station, fenêtre ou campagne incompatible.")
        weather = model.weather(raw, cutoff)
        selected = model.optical(shots, year, cutoff)
        history = model.reference(self.yields[code], year, cutoff)
        base = fmean(r["value"] for r in history) if history else None
        return dict(
            code=code,
            region=site["region"],
            station_id=site["station"],
            year=year,
            month=cutoff.month,
            as_of=cutoff.isoformat(),
            square=self.squares.get(code),
            weather=weather,
            shots=selected,
            history=history,
            base=base,
        )

    def simulate(self, cutoff: date, provided: Data | None = None) -> tuple[list[Data], list[Data]]:
        if cutoff.month not in model.MONTHS or cutoff.day != 1:
            raise ValueError("Choisir le premier mai, juin ou juillet.")
        codes = [provided["code"]] if provided else list(self.sites)
        tests = [self.read(c, cutoff.year, cutoff, provided) for c in codes]
        regions = sorted({r["region"] for r in tests})
        train = []
        for code, records in self.yields.items():
            for y in range(2014, min(cutoff.year - 1, 2026)):
                target = records.get(y)
                if (
                    not target
                    or not dated.known(target.get("available"), date(y, 1, 1), cutoff)
                    or target["value"] is None
                    or not target["area"]
                ):
                    continue
                sample = self.read(code, y, cutoff)
                if sample["base"] and sample["weather"]:
                    train.append((sample, target))
        fits = []
        for region in regions:
            excluded = {s["station"] for s in self.sites.values() if s["region"] == region}
            group = [r for r in tests if r["region"] == region]
            for panel in model.PANELS:
                examples = []
                for sample, label in train:
                    if (
                        sample["region"] == region
                        or sample["station_id"] in excluded
                        or (panel == "image" and not sample["shots"])
                    ):
                        continue
                    x = _features(sample, panel)
                    x.update(
                        delta=100 * (label["value"] / sample["base"] - 1),
                        available=max(x["available"], label["available"]),
                        source=label["source"],
                    )
                    examples.append(x)
                targets = []
                for row in group:
                    reason = _reason(row, panel)
                    row[panel] = dict(reason=reason, predictions=None)
                    if reason is None:
                        targets.append(_features(row, panel))
                if not targets:
                    continue
                estimates, audit = model.issue(examples, targets, cutoff, region, excluded, panel)
                fits.append(audit)
                for row in group:
                    if row["code"] in estimates:
                        row[panel].update(estimates[row["code"]])
                    elif not row[panel]["reason"]:
                        row[panel]["reason"] = (
                            "Moins de dix exemples ou de deux campagnes hors région."
                        )
        return tests, fits


def _reason(row: Data, panel: str) -> str | None:
    if panel == "image" and not row["square"]:
        return "Département hors des 30 carrés satellites fixes."
    if not row["base"]:
        return (
            "Cinq rendements publiés sur les huit années précédentes sont nécessaires, "
            "dont un sur les trois dernières années. Leur moyenne doit être positive."
        )
    if not row["weather"]:
        return "Météo indisponible avant cette date ou moins de 95 % de jours complets."
    if panel == "image" and not row["shots"]:
        return "Aucune image datée à temps avec au moins 60 % du carré exploitable."
    return None


def _features(row: Data, panel: str) -> Data:
    x = dict(row["weather"]["x"])
    stamps = [row["weather"]["available"], *(r["available"] for r in row["history"])]
    if panel == "image":
        stamps.extend(s["available"] for s in row["shots"])
        for key in ("ndvi", "ndmi"):
            x[key] = fmean(s[key] for s in row["shots"])
    return {k: row[k] for k in ("code", "region", "year", "base")} | dict(
        station=row["station_id"],
        x=x,
        available=max(stamps),
        years=[s["year"] for s in row["history"]],
    )


def verify(rows: list[Data], archive: Archive) -> list[Data]:
    """Cross the outcome boundary only once, after issuing all dates."""
    checked = []
    for r in rows:
        result = archive.yields[r["code"]].get(r["year"])
        value = result["value"] if result else None
        delta = 100 * (value / r["base"] - 1) if value is not None and r["base"] else None
        checked.append(
            r
            | dict(
                actual=value,
                change=delta,
                drop=int(value <= 0.9 * r["base"]) if delta is not None else None,
                release=result["available"] if result else None,
            )
        )
    return checked


@lru_cache(maxsize=1)
def _build() -> tuple[Data, bytes]:
    archive = Archive()
    pending = []
    fits = []
    for y in model.YEARS:
        for m in model.MONTHS:
            rows, params = archive.simulate(date(y, m, 1))
            fits.extend(params)
            pending.extend(rows)
    frozen = hashlib.sha256(_json(pending)).hexdigest()
    rows = verify(pending, archive)
    pictures = {}
    for row in rows:
        if row["image"]["predictions"]:
            code, year, month = row["code"], row["year"], row["month"]
            shot = row["shots"][-1]
            half = 1 if date.fromisoformat(shot["date"]).day <= 15 else 2
            key = f"{code}-{year}-{month}"
            pictures[key] = {
                i: "data:image/png;base64,"
                + base64.b64encode(spring.image("wine", code, year, month - 2, half, i)).decode()
                for i in INDICES
            }
    audit = _json(
        dict(
            fits=fits,
            harvest=archive.versions,
            weather=risk_weather.report()["sources"],
            scenes=archive.images,
        )
    )
    data = dict(
        schema=1,
        years=list(model.YEARS),
        months=list(model.MONTHS),
        editions=archive.editions,
        panels=model.PANELS,
        features=model.FEATURES,
        penalty=model.PENALTY,
        issued_sha256=frozen,
        audit_sha256=hashlib.sha256(audit).hexdigest(),
        sites=archive.sites,
        rows=rows,
        pictures=pictures,
        summaries={p: model.summary(rows, p) for p in model.PANELS},
    )
    return data | dict(version=hashlib.sha256(_json(data)).hexdigest()), audit


def report() -> Data:
    return _build()[0]


def example(archive: Archive) -> Data:
    code = "33"
    day = date(2025, 7, 1)
    raw = archive.raw(code, day.year, day.month)
    shots = archive.shots[code, day.year, day.month - 2]
    selected = model.optical(shots, day.year, day)
    return dict(
        code=code,
        as_of=day.isoformat(),
        weather=raw,
        shots=[
            s | dict(proof=archive.images[s["scene_id"]])
            for s in shots
            if s["scene_id"] in {v["scene_id"] for v in selected}
        ],
    )


def predict(archive: Archive, packet: Data) -> Data:
    """Issue a single dated bulletin. External measurements are user-supplied."""
    cutoff = date.fromisoformat(packet["as_of"])
    if (
        set(packet) != {"code", "as_of", "weather", "shots"}
        or packet["code"] not in archive.sites
        or cutoff.year not in range(2021, 2028)
        or cutoff.day != 1
        or cutoff.month not in model.MONTHS
    ):
        raise ValueError("Échéance ou structure du bulletin incompatible.")
    raw = packet["weather"]
    if len(raw["sources"]) != cutoff.month - 4:
        raise ValueError("Il faut une édition pour chaque mois de mars à M−2.")
    versions = [risk_weather._edition(s, cutoff.year, i) for i, s in enumerate(raw["sources"], 3)]
    if (
        raw["station_available"] != risk_weather.report()["station_available"]
        or raw["available"] != max(raw["station_available"], *versions)
        or raw["available"] >= packet["as_of"]
    ):
        raise ValueError("Édition météo inconnue ou trop tardive.")
    for day in raw["days"]:
        for key in ("rain_valid", "temp_valid"):
            if type(day[key]) is not int or not 0 <= day[key] <= 8:
                raise ValueError("Nombre de relevés invalide.")
    for shot in packet["shots"]:
        proof = shot["proof"]
        frost_extra._validate(shot["scene_id"], proof)
        if (
            proof["available"] != shot["available"]
            or proof["date"] != shot["date"]
            or not shot["available"]
            or shot["available"] >= packet["as_of"]
        ):
            raise ValueError("Édition satellite inconnue ou trop tardive.")
    (row,), fits = archive.simulate(cutoff, packet)
    return dict(
        issue=row,
        fits=fits,
        input_sha256=hashlib.sha256(_json(packet)).hexdigest(),
        editions=archive.editions,
        features=model.FEATURES,
        unit="hl/ha",
        crop="wine",
    )


def _table(data: Data) -> bytes:
    rows = []
    for row in data["rows"]:
        for panel in model.PANELS:
            group = row[panel]
            for method in model.PANELS[panel]:
                p = (group["predictions"] or {}).get(method, {})
                rows.append(
                    dict(
                        code=row["code"],
                        as_of=row["as_of"],
                        panel=panel,
                        method=method,
                        station=row["station_id"],
                        weather_edition=(row["weather"] or {}).get("available"),
                        scenes=" ".join(s["scene_id"] for s in row["shots"])
                        if panel == "image"
                        else "",
                        history=" ".join(str(s["year"]) for s in row["history"]),
                        train=group.get("n"),
                        train_edition=group.get("latest"),
                        baseline=row["base"],
                        **{k: p.get(k) for k in ("value", "change", "low", "high", "risk")},
                        reason=group["reason"],
                        actual=row["actual"],
                        drop=row["drop"],
                        released=row["release"],
                    )
                )
    return csv_table(rows)


@lru_cache(maxsize=1)
def bundle() -> bytes:
    data, audit = _build()
    files = {
        "manifest.json": _json(data),
        "audit.json": audit,
        "predictions.csv": _table(data),
        "exemple.json": _json(example(Archive())),
        "LIRE.txt": README.encode(),
    }
    files["sha256.json"] = _json({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        for name, raw in files.items():
            save(archive, name, raw)
    return out.getvalue()


README = """OrbitRisk · Vigne · Estimations avant récolte
Le CSV est en hl/ha. Chaque ligne décrit une méthode à une échéance.
La variation est exprimée en pourcentage de la moyenne des cinq dernières
récoltes publiées et utilisables sur huit ans. La dernière doit dater de
trois ans au plus. Le risque entre 0 et 1 estime une baisse d’au moins 10 %.
Une absence de prévision est motivée. Les observations finales servent au bilan.

Le 1er mai, juin ou juillet à 00 h UTC, les mesures s’arrêtent fin mars, avril
ou mai. Les éditions sont strictement antérieures à la date d’émission.
L’apprentissage s’arrête à N−2 et exclut la région et ses stations.
Les méthodes d’un volet utilisent les mêmes exemples. Les deux volets et
les trois dates peuvent couvrir les mêmes récoltes et ne s’additionnent pas.
Les bornes empiriques utilisent les centiles 10 et 90 des erreurs historiques
en retirant une campagne à tour de rôle. Leur couverture future est inconnue.

Le manifeste contient les prévisions, les références et les bilans. Le fichier
audit.json contient les coefficients et les sources. Données DGDDI, SYNOP
Météo-France, stations NOAA et Sentinel-2 L2A via Earth Search. Les images
portent sur des carrés fixes de végétation, sans masque annuel de vigne.
Le NDMI décrit le couvert végétal. Il ne mesure pas directement l’eau du sol.

Pour rejouer le bulletin de Gironde sans les résultats finaux, lancer dans
l’environnement Python du projet la commande suivante.
python -m orbitrisk.catalog.preharvest --input exemple.json
Consulter docs/PREHARVEST.md pour les conventions de nouvelles observations.
"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    args = cli.add_mutually_exclusive_group(required=True)
    args.add_argument("--example", action="store_true")
    args.add_argument("--input", type=Path)
    opts = cli.parse_args()
    try:
        archive = Archive()
        print(
            _json(
                example(archive)
                if opts.example
                else predict(archive, json.loads(opts.input.read_bytes()))
            ).decode()
        )
    except (ValueError, TypeError, KeyError, OSError) as exc:
        cli.error(str(exc))
