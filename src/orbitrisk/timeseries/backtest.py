"""Expanding-window agricultural hindcasts with paired dates and optional regional exclusion."""

import hashlib
import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import forecast, training
from orbitrisk.timeseries.backtest_metrics import summarize

Data = dict[str, Any]
MONTHS = (4, 5, 6, 7, 8)
END = 2025
SCHEMA = 1
# INSEE membership of the metropolitan boundaries used by the harvest map.
REGIONS = {
    "11": ["75", "77", "78", "91", "92", "93", "94", "95"],
    "24": ["18", "28", "36", "37", "41", "45"],
    "27": ["21", "25", "39", "58", "70", "71", "89", "90"],
    "28": ["14", "27", "50", "61", "76"],
    "32": ["02", "59", "60", "62", "80"],
    "44": ["08", "10", "51", "52", "54", "55", "57", "67", "68", "88"],
    "52": ["44", "49", "53", "72", "85"],
    "53": ["22", "29", "35", "56"],
    "75": ["16", "17", "19", "23", "24", "33", "40", "47", "64", "79", "86", "87"],
    "76": ["09", "11", "12", "30", "31", "32", "34", "46", "48", "65", "66", "81", "82"],
    "84": ["01", "03", "07", "15", "26", "38", "42", "43", "63", "69", "73", "74"],
    "93": ["04", "05", "06", "13", "83", "84"],
    "94": ["2A", "2B"],
}


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    crop: harvest.Crop = "wheat"
    target: Literal["yield_ha", "change_pct", "drop_10"] = "drop_10"
    features: Literal["all", "weather", "satellite", "site"] = "all"
    test_from: int = Field(default=2019, ge=2019, le=2025)
    lag: int = Field(default=2, ge=1, le=2)
    holdout: str = "all"
    dated_only: bool = False
    match_features: bool = False

    @field_validator("holdout")
    @classmethod
    def validate_region(cls, value: str) -> str:
        if value != "all" and value not in REGIONS:
            raise ValueError("Région métropolitaine inconnue.")
        return value

    def snapshot(self, month: int, year: int) -> training.Options:
        return training.Options(
            crop=self.crop, target=self.target, features=self.features, as_of=month, test_from=year
        )


def datasets(options: Options) -> dict[int, Data]:
    tables = {m: training.build(options.snapshot(m, options.test_from)) for m in MONTHS}
    if options.match_features and options.features != "all":
        # Keep the selected X columns. Only copy coverage exclusions, so differences
        # between feature sets cannot be due to adding or losing department-years.
        for month, table in tables.items():
            spec = options.snapshot(month, options.test_from).model_copy(update={"features": "all"})
            complete = training.build(spec)
            for row, full in zip(table["rows"], complete["rows"], strict=True):
                if row["id"] != full["id"] or (full["eligible"] and not row["eligible"]):
                    raise ValueError("Observations incompatibles entre groupes de variables.")
                row.update(eligible=full["eligible"], reasons=full["reasons"])
    return tables


def _inputs(data: dict[int, Data]) -> dict[int, dict[str, Data]]:
    tables = {}
    for month in MONTHS:
        rows = data[month]["rows"]
        table = {r["id"]: r for r in rows}
        unique = {(r["department"], r["year"]) for r in rows}
        if len(table) != len(rows) or len(unique) != len(rows):
            raise ValueError("Doublon de campagne départementale.")
        tables[month] = table
    first = tables[MONTHS[0]]
    for month, table in tables.items():
        if first.keys() != table.keys():
            raise ValueError("Campagnes incohérentes entre dates.")
        for key, r in table.items():
            ref = first[key]
            if any(r[k] != ref[k] for k in ("year", "department", "y", "notice")):
                raise ValueError("Cible ou territoire incohérent entre dates.")
            end = date(r["year"], month - 1, 1) - timedelta(days=1)
            if r["as_of"] != date(r["year"], month, 1).isoformat() or (
                r["observed_through"] != end.isoformat()
            ):
                raise ValueError("Fenêtre d’observation incohérente.")
    return tables


def _fit_rows(
    options: Options,
    rows: list[Data],
    common: set[str],
    excluded: set[str],
    year: int,
    month: int,
) -> tuple[list[Data], Data]:
    """Only historical *labels* require notice and reference checks. X never contains labels."""
    cutoff = date(year, month, 1).isoformat()
    eligible = []
    audit: Data = dict(
        cutoff=cutoff,
        year=year,
        month=month,
        held_out=0,
        embargoed=0,
        late=0,
        unknown_blocked=0,
        unknown_included=0,
        unpaired=0,
    )
    notices = {(r["department"], r["year"]): r["notice"] for r in rows if r["year"] < year}
    for r in rows:
        code, n = r["department"], r["year"]
        if n >= year:
            continue
        if code in excluded:
            audit["held_out"] += 1
            continue
        if n > year - options.lag:
            audit["embargoed"] += 1
            continue
        if r["id"] not in common:
            audit["unpaired"] += 1
            continue
        start = n if options.target == "yield_ha" else n - 5
        dates = [notices.get((code, y)) for y in range(start, n + 1)]
        if any(d and d > cutoff for d in dates):
            audit["late"] += 1
            continue
        if None in dates:
            if options.dated_only:
                audit["unknown_blocked"] += 1
                continue
            audit["unknown_included"] += 1
        eligible.append(dict(id=r["id"], year=n, department=code, x=r["x"], y=r["y"]))
    audit.update(
        train_n=len(eligible),
        first_year=eligible[0]["year"] if eligible else None,
        last_year=eligible[-1]["year"] if eligible else None,
    )
    return eligible, audit


def _stability(summary: Data, metric: str) -> None:
    """Check that the pooled advantage survives removing *any one* test campaign."""
    years = summary["years"]
    for method, comparison in summary["comparisons"].items():
        gains = {}
        if len(years) >= 2:
            for omitted in years:
                others = [v for y, v in summary["annual"].items() if int(y) != omitted]
                gains[str(omitted)] = math.fsum(
                    (v["baseline"][metric] - v[method][metric]) * v[method]["n"] for v in others
                ) / sum(v[method]["n"] for v in others)
        comparison["gain_without_year"] = gains
        comparison["repeated"] = (
            len(years) >= 3
            and comparison["years_better"] * 3 >= 2 * len(years)
            and summary["scores"][method][metric] < summary["scores"]["baseline"][metric]
            and min(gains.values()) > 0
        )


def evaluate(
    options: Options,
    data: dict[int, Data],
    progress: Callable[[int, int], None] | None = None,
) -> Data:
    tables = _inputs(data)
    first = data[MONTHS[0]]
    features = [f["key"] for f in first["features"]]
    for month, d in data.items():
        if (
            d["options"] != options.snapshot(month, options.test_from).model_dump()
            or d["features"] != first["features"]
            or d["environment_sha256"] != first["environment_sha256"]
            or d["harvest_sha256"] != first["harvest_sha256"]
        ):
            raise ValueError("Les éditions ou les paramètres des données diffèrent.")

    excluded = set(REGIONS.get(options.holdout, []))
    common = set.intersection(
        *({key for key, r in table.items() if r["eligible"]} for table in tables.values())
    )
    base = tables[MONTHS[0]]
    order = sorted(base, key=lambda k: (base[k]["year"], base[k]["department"]))
    tests = {
        k
        for k in order
        if base[k]["year"] >= options.test_from
        and (not excluded or base[k]["department"] in excluded)
    }
    if not tests & common:
        raise forecast.InsufficientData("Aucune récolte comparable aux cinq dates pour cette zone.")
    if options.dated_only and not any(r["notice"] for r in base.values()):
        raise forecast.InsufficientData(
            "Aucune notice de récolte datée pour cette culture. Les dates de première diffusion "
            "sont inconnues dans cette archive."
        )

    metric = "brier" if options.target == "drop_10" else "mae"
    predictions: dict[int, dict[str, Data]] = {m: {} for m in MONTHS}
    folds = []
    version_sklearn = None
    for month, table in tables.items():
        rows = [table[k] for k in order]
        for year in range(options.test_from, END + 1):
            if progress:
                progress(year, month)
            train, audit = _fit_rows(options, rows, common, excluded, year, month)
            folds.append(audit)
            candidates = [
                r for r in rows if r["id"] in tests and r["year"] == year and r["eligible"]
            ]
            audit.update(test_n=len(candidates), error=None)
            if not candidates:
                audit["error"] = "Aucune récolte évaluable."
                continue
            try:
                model = forecast._fit(options.snapshot(month, year), features, train)
            except forecast.InsufficientData as exc:
                audit["error"] = str(exc)
                continue
            version_sklearn = model["sklearn_version"]
            audit.update(
                train_sha256=model["train_sha256"],
                model_sha256=hashlib.sha256(forecast._json(model)).hexdigest(),
            )
            for r in candidates:
                predictions[month][r["id"]] = dict(
                    id=r["id"],
                    department=r["department"],
                    year=year,
                    actual=r["y"],
                    observed_through=r["observed_through"],
                    as_of=r["as_of"],
                    predictions=forecast.predict(model, r["department"], r["x"]),
                    outside=forecast._outside(model, r["x"]),
                    small_area=r["small_area"],
                )

    # Scoring support is determined only after every forecast. Never use later
    # months from the evaluated season to fit a model or pick its test inputs.
    paired = set.intersection(*(set(p) for p in predictions.values()))
    if not paired:
        raise forecast.InsufficientData(
            "Pas assez d’années ou de classes pour entraîner et évaluer aux cinq dates."
        )
    for fold in folds:
        fold["paired_n"] = sum(base[k]["year"] == fold["year"] for k in paired)
    skipped = []
    for key in order:
        if key in tests and key not in paired:
            reasons = {
                str(m): tables[m][key]["reasons"] or ["fit"]
                for m in MONTHS
                if key not in predictions[m]
            }
            skipped.append(
                dict(
                    id=key,
                    year=base[key]["year"],
                    department=base[key]["department"],
                    reasons=reasons,
                )
            )
    horizons = []
    for month in MONTHS:
        records = [predictions[month][k] for k in order if k in paired]
        summary = summarize(options.target, records)
        _stability(summary, metric)
        horizons.append(
            dict(month=month, available=len(predictions[month]), rows=records, **summary)
        )
    return dict(
        schema=SCHEMA,
        options=options.model_dump(),
        crop_label=first["crop_label"],
        features=first["features"],
        yield_unit=first["yield_unit"],
        target_unit=first["target_unit"],
        primary_metric=metric,
        reference=forecast.REFERENCES[options.target],
        policy={k: v for k, v in first["policy"].items() if k != "split"},
        environment_sha256=first["environment_sha256"],
        harvest_sha256=first["harvest_sha256"],
        sklearn_version=version_sklearn,
        limitations=first["limitations"],
        counts=dict(published=len(tests), paired=len(paired), excluded=len(skipped)),
        years=horizons[0]["years"],
        folds=folds,
        horizons=horizons,
        excluded=skipped,
        reason_labels={**first["reason_labels"], "fit": "Apprentissage impossible"},
        held_out=sorted(excluded),
        verified_historical_availability=False,
    )
