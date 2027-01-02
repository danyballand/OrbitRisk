"""National yield transfer experiments with independent local baselines and frozen scores."""

import gzip
import hashlib
import io
import json
from functools import cache
from pathlib import Path
from statistics import fmean
from typing import Any, Literal
from zipfile import ZipFile

from orbitrisk.catalog import global_harvest
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import global_transfer as model
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
Crop = Literal["wheat", "maize", "rice", "soy", "potato"]
WEATHER = Path(__file__).with_name("global_weather.json.gz")
DIGEST = "a417687e48c91057cb0cf04d0b6e1771bf5b01409085842e8d03b052ff255da5"
YEARS = range(2005, 2026)
TRAIN_START = 1992


@cache
def weather() -> Data:
    raw = gzip.decompress(WEATHER.read_bytes())
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Édition météo ou calendrier incompatible.")
    data: Data = json.loads(raw)
    if data["schema"] != 1 or data["crops"].keys() != model.INTERACTIONS.keys():
        raise ValueError("Liste de cultures incompatible.")
    return data


def prepare(iso: str, crop: Crop, year: int, series: dict[int, Data], obs: Data | None) -> Data:
    """Expose the five preceding national yields with a full one-year embargo."""
    base_years = list(range(year - 6, year - 1))
    values = [series.get(y, {}).get("value") for y in base_years]
    base = None if None in values else fmean(float(v) for v in values if v is not None)
    reason = None
    if not base:
        reason = "Cinq récoltes consécutives de N−6 à N−2 et une moyenne positive sont nécessaires."
    elif obs is None:
        reason = "Pas de calendrier exploitable pour cette culture et ce pays."
    elif not obs["x"]:
        reason = (
            "Moins de trois pixels ou de 40 % des hectares du cycle avec onze saisons complètes."
        )
    return dict(
        iso=iso,
        year=year,
        crop=crop,
        base=base,
        reason=reason,
        as_of=obs["as_of"] if obs else None,
        through=obs["through"] if obs else None,
        x=obs["x"] if obs else None,
        predictions=None,
    )


def _sample(row: Data) -> Data:
    return {k: row[k] for k in ("iso", "year", "crop", "as_of", "through", "base", "x")}


def simulate(
    crop: Crop, records: dict[str, dict[int, Data]], observations: dict[str, dict[int, Data]]
) -> tuple[list[Data], Data]:
    """Release historical labels to training only once the embargo has elapsed."""
    backlog: dict[int, list[Data]] = {}
    train: list[Data] = []
    pending = []
    audit: Data = {}
    for year in range(TRAIN_START, YEARS.stop):
        for old in backlog.pop(year - 2, []):
            actual = records[old["iso"]].get(year - 2, {}).get("value")
            if actual is not None:
                train.append(old | dict(delta=100 * (actual / old["base"] - 1)))
        rows = [
            prepare(iso, crop, year, series, observations.get(iso, {}).get(year))
            for iso, series in records.items()
        ]
        tests = [_sample(row) for row in rows if not row["reason"]]
        backlog[year] = tests
        if year not in YEARS:
            continue
        estimates, folds = model.issue(train, tests, year, crop)
        audit[str(year)] = dict(train_end=len(train), folds=folds)
        for fold in folds:
            row = next(r for r in rows if r["iso"] == fold["iso"])
            row.update(
                predictions=estimates.get(fold["iso"]),
                n=fold["n"],
                countries=len(fold["countries"]),
                local_n=fold["pooled_n"] - fold["n"],
                reason=fold["reason"],
            )
        pending.extend(rows)
    return pending, dict(epochs=audit, train=train)


def score(rows: list[Data]) -> Data:
    issued = [r for r in rows if r["predictions"]]
    valid = [r for r in issued if r["actual"] is not None]
    metrics = {}
    for method in model.METHODS:
        if not valid:
            break
        errors = [r["predictions"][method] - r["actual"] for r in valid]
        normalized = [abs(e) * 100 / r["base"] for e, r in zip(errors, valid, strict=True)]
        metrics[method] = dict(
            mae=fmean(map(abs, errors)),
            bias=fmean(errors),
            normalized=fmean(normalized),
            wins=sum(
                abs(e) < abs(r["base"] - r["actual"]) for e, r in zip(errors, valid, strict=True)
            ),
        )
    return dict(
        n=len(valid),
        issued=len(issued),
        countries=len({r["iso"] for r in valid}),
        years=len({r["year"] for r in valid}),
        metrics=metrics,
    )


def _hash(data: Any) -> str:
    return hashlib.sha256(_json(data)).hexdigest()


@cache
def _build(crop: Crop) -> tuple[Data, bytes]:
    if crop not in model.INTERACTIONS:
        raise ValueError("Culture inconnue.")
    db = global_harvest.load()
    world = weather()
    selected = [r for r in db["records"] if r["crop"] == crop]
    records: dict[str, dict[int, Data]] = {}
    for r in selected:
        records.setdefault(r["iso"], {})[r["year"]] = r
    coverage = world["crops"][crop]
    observations = {iso: {r["year"]: r for r in c["series"]} for iso, c in coverage.items()}
    pending, audit = simulate(crop, records, observations)
    digest = _hash(pending)
    rows = []
    for r in pending:
        label = records[r["iso"]].get(r["year"], {})
        exposure = observations.get(r["iso"], {}).get(r["year"], {})
        rows.append(
            r
            | dict(
                actual=label.get("value"),
                flag=label.get("flag", ""),
                conditions=exposure.get("observed"),
                cells=exposure.get("cells"),
                coverage=exposure.get("coverage"),
            )
        )
    features = world["features"]
    countries = {}
    for iso, series in records.items():
        local = [r for r in rows if r["iso"] == iso]
        countries[iso] = dict(
            name=db["names"][iso],
            calendar=coverage.get(iso, {}).get("calendar"),
            values=[series.get(y, {}).get("value") for y in global_harvest.YEARS],
            scores=score(local),
            mapped=iso in features,
        )
    policies = dict(
        international_sha256=digest,
        unit="t/ha",
        crop=crop,
        schema=1,
        harvest=db["version"],
        weather=DIGEST,
        retrospective=True,
        interactions=[[model.COLUMNS[i], model.COLUMNS[j]] for i, j in model.INTERACTIONS[crop]],
    )
    checks = _json(
        audit
        | dict(
            metadata=policies,
            calendar=coverage,
            labels=selected,
            sources=world["meta"],
            fao=db["meta"],
        )
    )
    data = policies | dict(
        years=list(YEARS),
        history=list(global_harvest.YEARS),
        countries=countries,
        rows=rows,
        scores=score(rows),
        official=score([r for r in rows if r["flag"] == "A"]),
        annual={str(y): score([r for r in rows if r["year"] == y]) for y in YEARS},
        flags=global_harvest.FLAGS,
        methods=list(model.METHODS),
        shapes={iso: c["geometry"] for iso, c in features.items()},
        audit_sha256=hashlib.sha256(checks).hexdigest(),
    )
    return data | dict(version=_hash(data)), checks


def report(crop: Crop) -> Data:
    return _build(crop)[0]


def _table(data: Data) -> bytes:
    return csv_table(
        [
            dict(
                iso=r["iso"],
                crop=data["crop"],
                year=r["year"],
                as_of=r["as_of"],
                through=r["through"],
                reference_t_ha=r["base"],
                actual_t_ha=r["actual"],
                flag=r["flag"],
                reason=r["reason"],
                train=r.get("n"),
                foreign_countries=r.get("countries"),
                local_train=r.get("local_n"),
                cells=r["cells"],
                coverage_pct=r["coverage"],
                **{k: (r["predictions"] or {}).get(k) for k in model.METHODS},
                **{"anomaly_" + k: (r["x"] or {}).get(k) for k in model.COLUMNS},
                **{k: (r["conditions"] or {}).get(k) for k in model.COLUMNS},
            )
            for r in data["rows"]
        ]
    )


@cache
def bundle(crop: Crop) -> bytes:
    data, audit = _build(crop)
    db = global_harvest.load()
    geo = dict(
        type="FeatureCollection",
        features=[
            dict(
                type="Feature", geometry=shape, properties=dict(iso=iso, name=db["names"].get(iso))
            )
            for iso, shape in data["shapes"].items()
        ],
    )
    files = {
        "manifest.json": _json(data),
        "audit.json": audit,
        "predictions.csv": _table(data),
        "harvests.csv": csv_table([r for r in db["records"] if r["crop"] == crop]),
        "countries.geojson": _json(geo),
        "LIRE.txt": README.encode(),
    }
    files["sha256.json"] = _json({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        for name, raw in files.items():
            save(archive, name, raw)
    return out.getvalue()


README = """OrbitRisk · Rendements internationaux · simulations rétrospectives
Rendements nationaux en t/ha, issus de FAOSTAT QCL, 1981–2025. Les valeurs sont
converties du kg/ha et les codes pays sont harmonisés. Drapeaux A officiel,
E estimé, X autre organisme, L non collecté. Les absences restent vides.
Source https://www.fao.org/faostat/en/#data/QCL · CC BY 4.0.

Les calendriers et surfaces historiques SAGE de Sacks et coll. et Monfreda et coll.
déterminent la saison dominante de chaque pays. La première date du mois précédant
la récolte principale coupe la fenêtre climatique. Les éditions ont été révisées.
Les champs ne représentent pas des bulletins publiés en temps réel.
Climat CRU-TS v4.10 · Climatic Research Unit, University of East Anglia
Harris et coll. 2020 · https://doi.org/10.1038/s41597-020-0453-3
Base dérivée sous ODbL 1.0, contenus sous DbCL 1.0. Limites Natural Earth.
Calendriers https://doi.org/10.1111/j.1466-8238.2010.00551.x

Chaque ligne de predictions.csv concerne un pays, une culture et une campagne.
La moyenne locale utilise N−6 à N−2. Drift reprend la variation moyenne
étrangère sans les variables météo. Drift, weather et specific excluent
les exemples du pays cible de l’ajustement. Pooled permet leur inclusion.
Les anomalies comparent le climat aux dix saisons antérieures sur pixels communs.
Les températures sont en °C, la pluie et le déficit climatique en mm.
Dans audit.json, prendre les train_end premières lignes de train pour chaque
campagne puis retirer le pays testé sauf pour pooled. Les sources, les séries,
les paramètres et les motifs d’abstention permettent le contrôle du calcul.
Voir docs/INTERNATIONAL.md et docs/GLOBAL_TRANSFER.md dans le dépôt.
"""
