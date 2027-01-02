"""Spring yield experiments. Keep dated issues separate from revised soil and harvest data."""

import hashlib
import io
from datetime import date
from functools import lru_cache
from statistics import fmean
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import harvest, preharvest, risk_weather, season_soil
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import dated, season_climate, season_models, season_validation
from orbitrisk.timeseries.forecast import _json
from orbitrisk.timeseries.preharvest import MONTHS, YEARS, reference

Data = dict[str, Any]
SOIL = ["soil_mm", "soil_anomaly_mm"]
COVERAGE = 80
EXTRA = {"dated": [], "reserve": SOIL, "microwave": SOIL + ["moisture"]}


def history(records: dict[int, Data], year: int, cutoff: date, strict: bool) -> list[Data]:
    if strict:
        return reference(records, year, cutoff)
    # The final vintage cannot be assigned a historical publication date.
    rows = [
        r
        for y in range(year - 1, year - 9, -1)
        if (r := records.get(y)) and r["value"] is not None and r["area"]
    ][:5]
    if len(rows) < 5 or rows[0]["year"] < year - 3 or not any(r["value"] for r in rows):
        return []
    return rows[::-1]


class Inputs:
    """Read each station window once across all crops and experimental panels."""

    def __init__(self) -> None:
        self.archive = preharvest.Archive()
        self.climate = season_climate.Climate(self.archive)
        self.sites = self.archive.sites
        self.soil = {(r["code"], r["year"], r["month"]): r for r in season_soil.load()["records"]}
        self.excluded = {
            region: {s["station"] for s in self.sites.values() if s["region"] == region}
            for region in sorted({s["region"] for s in self.sites.values()})
        }
        self.windows: dict[tuple[str, int, date], Data | None] = {}

    def weather(self, code: str, year: int, cutoff: date) -> Data | None:
        key = self.sites[code]["station"], year, cutoff
        if key not in self.windows:
            self.windows[key] = self.climate.features(code, year, cutoff)
        return self.windows[key]

    def ground(self, code: str, year: int, month: int) -> Data:
        current = self.soil[code, year, month]
        values = [
            r["soil_mm"]
            for y in range(2014, year)
            if (r := self.soil[code, y, month])["coverage"] >= COVERAGE and r["soil_mm"] is not None
        ]
        mm = current["soil_mm"] if current["coverage"] >= COVERAGE else None
        return dict(
            soil_mm=mm,
            soil_anomaly_mm=mm - fmean(values) if mm is not None and len(values) >= 3 else None,
            soil_n=len(values),
            moisture=current["moisture"],
            moisture_coverage=current.get("moisture_coverage"),
            moisture_days=current.get("moisture_days"),
        )


@lru_cache(maxsize=1)
def _inputs() -> Inputs:
    return Inputs()


def _yields(crop: harvest.Crop, inputs: Inputs) -> dict[str, dict[int, Data]]:
    if crop == "wine":
        return inputs.archive.yields
    records: dict[str, dict[int, Data]] = {c: {} for c in inputs.sites}
    for r in harvest.load()[0].records:
        if r.crop == crop and r.department in records:
            records[r.department][r.year] = dict(
                year=r.year, area=r.area, value=r.yield_ha, source=r.source, available=None
            )
    return records


def _sample(
    inputs: Inputs, records: dict[int, Data], code: str, year: int, cutoff: date, panel: str
) -> tuple[Data | None, str | None]:
    dated_only = panel == "dated"
    prior = history(records, year, cutoff, dated_only)
    if not prior:
        return None, "Référence insuffisante ou trop ancienne."
    weather = inputs.weather(code, year, cutoff)
    if not weather:
        return None, "Météo incomplète, édition tardive ou moins de trois printemps comparables."
    x = weather["water"] | weather["x"]
    latest = weather["available"]
    if dated_only:
        latest = max(latest, *(r["available"] for r in prior))
    else:
        soil = inputs.ground(code, year, cutoff.month - 2)
        if soil["soil_anomaly_mm"] is None:
            return None, "Réserve en eau ou historique du sol insuffisant."
        if panel == "microwave" and soil["moisture"] is None:
            return (
                None,
                "Humidité satellite indisponible pour cette période ou couverture insuffisante.",
            )
        x.update({k: soil[k] for k in EXTRA[panel]})
    site = inputs.sites[code]
    return dict(
        code=code,
        year=year,
        region=site["region"],
        station=site["station"],
        base=fmean(r["value"] for r in prior),
        history=[r["year"] for r in prior],
        x=x,
        available=latest,
    ), None


def _train(
    inputs: Inputs, records: dict[str, dict[int, Data]], cutoff: date, panel: str
) -> list[Data]:
    samples = []
    for code, series in records.items():
        for year in range(2017, cutoff.year - 1):
            target = series.get(year)
            if not target or target["value"] is None:
                continue
            if panel == "dated" and not dated.known(target["available"], date(year, 1, 1), cutoff):
                continue
            sample, _ = _sample(inputs, series, code, year, cutoff, panel)
            if sample:
                if panel == "dated":
                    sample["available"] = max(sample["available"], target["available"])
                samples.append(
                    sample
                    | dict(
                        delta=100 * (target["value"] / sample["base"] - 1), source=target["source"]
                    )
                )
    return samples


def simulate(
    inputs: Inputs, records: dict[str, dict[int, Data]], cutoff: date, panels: list[str]
) -> tuple[list[Data], Data]:
    """Collect targets without reading the harvest of the year being tested."""
    rows: dict[str, Data] = {}
    for code, site in inputs.sites.items():
        weather = inputs.weather(code, cutoff.year, cutoff)
        rows[code] = dict(
            code=code,
            region=site["region"],
            year=cutoff.year,
            month=cutoff.month,
            as_of=cutoff.isoformat(),
            ground=inputs.ground(code, cutoff.year, cutoff.month - 2),
            climate={k: weather[k] for k in ("x", "years", "available", "through")}
            if weather
            else None,
        )
    audit = {}
    for panel in panels:
        targets = []
        for code, row in rows.items():
            sample, reason = _sample(inputs, records[code], code, cutoff.year, cutoff, panel)
            row[panel] = dict(
                reason=reason, predictions=None, history=sample["history"] if sample else []
            )
            if sample:
                targets.append(sample)
        examples = _train(inputs, records, cutoff, panel) if targets else []
        folds = []
        for region, excluded in inputs.excluded.items():
            tests = [t for t in targets if t["region"] == region]
            if not tests:
                continue
            indices = [
                i
                for i, t in enumerate(examples)
                if t["region"] != region and t["station"] not in excluded
            ]
            train = [examples[i] for i in indices]
            pred, fit = season_models.issue(train, tests, cutoff, region, excluded, EXTRA[panel])
            folds.append(fit | dict(indices=indices, codes=[t["code"] for t in tests]))
            for test in tests:
                run = rows[test["code"]][panel]
                run.update(n=fit["n"], years=fit["years"], latest=fit["latest"])
                if test["code"] in pred:
                    run["predictions"] = pred[test["code"]]
                else:
                    run["reason"] = "Moins de dix exemples ou de deux campagnes hors région."
        audit[panel] = dict(train=examples, tests=targets, folds=folds)
    return list(rows.values()), audit


def _digest(obj: Any) -> str:
    return hashlib.sha256(_json(obj)).hexdigest()


@lru_cache(maxsize=5)
def _build(crop: harvest.Crop) -> tuple[Data, bytes]:
    inputs = _inputs()
    records = _yields(crop, inputs)
    panels = {
        k: season_models.methods(v) for k, v in EXTRA.items() if k != "dated" or crop == "wine"
    }
    pending = []
    epochs = {}
    for year in YEARS:
        for month in MONTHS:
            cutoff = date(year, month, 1)
            rows, info = simulate(inputs, records, cutoff, list(panels))
            pending.extend(rows)
            epochs[cutoff.isoformat()] = info
    frozen = _digest(pending)
    checked = [r | dict(actual=records[r["code"]].get(r["year"], {}).get("value")) for r in pending]
    soil = season_soil.load()
    # Keep only editions used by this crop. Include original values for independent scoring.
    sources = {r["source"] for series in records.values() for r in series.values()}
    snapshot = harvest.load()[0]
    audit = _json(
        dict(
            epochs=epochs,
            harvest=records,
            editions={k: snapshot.sources[k].model_dump(mode="json") for k in sources},
            soil=soil["meta"],
            weather=risk_weather.report()["sources"],
        )
    )
    data = dict(
        schema=1,
        crop=crop,
        unit="hl/ha" if crop == "wine" else "t/ha",
        years=list(YEARS),
        months=list(MONTHS),
        sites=inputs.sites,
        panels=panels,
        seasons_sha256=frozen,
        audit_sha256=hashlib.sha256(audit).hexdigest(),
        editions=inputs.archive.editions | dict(soil=soil["version"]),
        rows=checked,
        summaries={k: season_validation.summary(checked, k, v) for k, v in panels.items()},
    )
    return data | dict(version=_digest(data)), audit


def report(crop: harvest.Crop) -> Data:
    return _build(crop)[0]


def _table(data: Data) -> bytes:
    rows = []
    for r in data["rows"]:
        for panel, methods in data["panels"].items():
            run = r[panel]
            for method in methods:
                rows.append(
                    dict(
                        code=r["code"],
                        crop=data["crop"],
                        unit=data["unit"],
                        as_of=r["as_of"],
                        panel=panel,
                        retrospective=int(panel != "dated"),
                        method=method,
                        station=data["sites"][r["code"]]["station"],
                        weather_edition=(r["climate"] or {}).get("available"),
                        **(r["climate"] or {}).get("x", {}),
                        **({k: r["ground"][k] for k in EXTRA[panel]} if panel != "dated" else {}),
                        history=" ".join(map(str, run["history"])),
                        train=run.get("n"),
                        estimate=(run["predictions"] or {}).get(method),
                        reason=run["reason"],
                        actual=r["actual"],
                    )
                )
    return csv_table(rows)


@lru_cache(maxsize=5)
def bundle(crop: harvest.Crop) -> bytes:
    data, audit = _build(crop)
    files = {
        "manifest.json": _json(data),
        "audit.json": audit,
        "predictions.csv": _table(data),
        "soil.json": _json(season_soil.load()),
        "LIRE.txt": README.encode(),
    }
    files["sha256.json"] = _json({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        for name, raw in files.items():
            save(archive, name, raw)
    return out.getvalue()


README = """OrbitRisk · Rendements départementaux de printemps
Chaque ligne du CSV représente une méthode, un volet, une échéance et un département.
Les estimations sont en tonnes par hectare ou en hectolitres par hectare pour les vins et moûts.
Une case vide signale une abstention ou une récolte inconnue. Les cohortes se recouvrent.

Seul dated (vigne) rejoue les éditions antérieures au premier mai, juin ou juillet.
reserve et microwave sont rétrospectifs. Les rendements et sols révisés n'étaient pas
nécessairement disponibles. Dans ces deux volets, available et latest des exemples
et ajustements désignent seulement les éditions météo. Les relevés s'arrêtent à M−2.
La température et la pluie sont comparées aux printemps précédents de la même station.
soil_mm désigne le stock TerraClimate en mm, moisture l'humidité volumique de surface
en m³/m³ (ESA CCI Soil Moisture COMBINED v09.2). Les deux quantités sont distinctes.

L'audit regroupe les exemples par échéance et volet. Les indices de chaque ajustement
désignent les lignes de train effectivement retenues, hors région et stations communes.
Les rendements de N et N−1 sont exclus des cibles d'apprentissage. La moyenne locale
retient cinq récoltes antérieures parmi les huit dernières, dont une depuis trois ans.
Les paramètres des modèles, le fichier soil.json et les éditions permettent le contrôle.
Consulter docs/SEASON_YIELDS.md pour les règles et les limites.
"""
