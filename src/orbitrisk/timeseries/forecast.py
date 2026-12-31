"""Frozen departmental models, evaluated strictly after their last training campaign."""

import hashlib
import io
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from statistics import median
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from orbitrisk.timeseries import training
from orbitrisk.timeseries.forecast_metrics import score

Data = dict[str, Any]
METHODS = ("baseline", "linear", "forest")
SCHEMA = 1
REFERENCES = {
    "yield_ha": (
        "Médiane des cinq dernières récoltes admissibles du département en apprentissage. "
        "Sous trois récoltes, médiane de toutes les lignes d’apprentissage."
    ),
    "change_pct": "Écart nul à la moyenne des cinq campagnes précédentes.",
    "drop_10": "Fréquence des baisses d’au moins 10 % dans l’ensemble d’apprentissage.",
}


class InsufficientData(ValueError):
    """The requested cohort does not support fitting or evaluating both estimators."""


@dataclass(frozen=True)
class Experiment:
    report: Data
    model: Data
    sources: Data
    training_rows: list[Data]


def _json(obj: Any) -> bytes:
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def _reference(target: str, rows: list[Data]) -> Data:
    values = [r["y"] for r in rows]
    if target == "change_pct":
        return dict(default=0.0, departments={})
    if target == "drop_10":
        return dict(default=math.fsum(values) / len(values), departments={})
    # Rows are in ascending campaign order. The reference stays fixed through the test.
    by_code: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        by_code[row["department"]].append(row["y"])
    return dict(
        default=median(values),
        departments={k: median(v[-5:]) for k, v in by_code.items() if len(v) >= 3},
    )


def predict(model: Data, department: str, x: dict[str, float]) -> Data:
    """Apply a locally trained JSON model. The observed harvest is never required."""
    from orbitrisk.timeseries import forecast_models

    if set(x) != set(model["features"]):
        raise ValueError("Variables manquantes ou inattendues pour ce modèle.")
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in x.values()):
        raise ValueError("Chaque variable doit être un nombre fini.")
    ref = model["baseline"]
    estimates = forecast_models.predict(model, x)
    return dict(baseline=ref["departments"].get(department, ref["default"]), **estimates)


def _outside(model: Data, x: dict[str, float]) -> list[str]:
    return [
        k for k in model["features"] if not model["ranges"][k][0] <= x[k] <= model["ranges"][k][1]
    ]


def _scores(target: str, rows: list[Data]) -> Data:
    actual = [r["actual"] for r in rows]
    return {k: score(target, actual, [r["predictions"][k] for r in rows]) for k in METHODS}


def _fit(options: training.Options, fields: list[str], rows: list[Data]) -> Data:
    from orbitrisk.timeseries import forecast_models

    if not rows or len({r["year"] for r in rows}) < 2:
        raise InsufficientData("Deux campagnes d’apprentissage au minimum sont nécessaires.")
    if options.target == "drop_10" and len({r["y"] for r in rows}) < 2:
        raise InsufficientData("Il faut des récoltes avec et sans baisse en apprentissage.")
    model = forecast_models.fit(options.target, fields, rows)
    limits = {}
    for key in fields:
        values = [r["x"][key] for r in rows]
        limits[key] = [min(values), max(values)]
    return dict(
        **model,
        schema=SCHEMA,
        options=options.model_dump(),
        train_sha256=hashlib.sha256(_json(rows)).hexdigest(),
        baseline=_reference(options.target, rows),
        ranges=limits,
    )


def evaluate(data: Data) -> Experiment:
    """Fit once, without tuning on validation or refitting on any held-out label."""
    opts = training.Options.model_validate(data["options"])
    target = opts.target
    validation_year = opts.test_from - 1
    cutoff = date(validation_year, opts.as_of, 1).isoformat()
    fields = [f["key"] for f in data["features"]]
    periods: dict[str, list[Data]] = {"validation": [], "test": []}
    skipped = []
    train = []
    held_out = []
    late = {
        (r["department"], r["year"])
        for r in data["rows"]
        if r["year"] < validation_year and r["notice"] and r["notice"] > cutoff
    }
    for row in sorted(data["rows"], key=lambda r: (r["year"], r["department"])):
        year = row["year"]
        split = (
            "train"
            if year < validation_year
            else "validation"
            if year == validation_year
            else "test"
        )
        if row["split"] != split:
            raise ValueError("Découpage des campagnes incohérent.")
        if split != "train":
            held_out.append(row)
        elif row["eligible"]:
            # A late harvest can also enter five subsequent relative labels.
            start = year if target == "yield_ha" else year - 5
            if any((row["department"], y) in late for y in range(start, year + 1)):
                skipped.append(row["id"])
                continue
            train.append(
                dict(
                    id=row["id"],
                    year=year,
                    department=row["department"],
                    x={key: row["x"][key] for key in fields},
                    y=row["y"],
                )
            )
    model = _fit(opts, fields, train)
    rows = []
    for r in held_out:
        row = dict(
            id=r["id"],
            year=r["year"],
            department=r["department"],
            split=r["split"],
            as_of=r["as_of"],
            observed_through=r["observed_through"],
            eligible=r["eligible"],
            reasons=r["reasons"],
            small_area=r["small_area"],
            harvest_source=r["harvest_source"],
            notice=r["notice"],
            actual=r["y"],
            x=r["x"],
            predictions=None,
            outside=[],
        )
        if r["eligible"]:
            row.update(
                predictions=predict(model, r["department"], r["x"]),
                outside=_outside(model, r["x"]),
            )
            periods[r["split"]].append(row)
        rows.append(row)
    if not all(periods.values()):
        raise InsufficientData("Il faut des observations utilisables en validation et en test.")
    scores = {k: _scores(target, group) for k, group in periods.items()}
    years = sorted({r["year"] for r in rows})
    annual = {}
    for y in years:
        group = [r for r in rows if r["year"] == y and r["eligible"]]
        annual[str(y)] = _scores(target, group) if group else None

    model_hash = hashlib.sha256(_json(model)).hexdigest()
    version = hashlib.sha256(f"{SCHEMA}:{data['version']}:{model_hash}".encode()).hexdigest()
    report = dict(
        version=version,
        schema=SCHEMA,
        model_sha256=model_hash,
        dataset_version=data["version"],
        train_sha256=model["train_sha256"],
        harvest_sha256=data["harvest_sha256"],
        environment_sha256=data["environment_sha256"],
        sklearn_version=model["sklearn_version"],
        options=opts.model_dump(),
        features=data["features"],
        policy=data["policy"],
        crop_label=data["crop_label"],
        yield_unit=data["yield_unit"],
        target_unit=data["target_unit"],
        reference=REFERENCES[target],
        years=years,
        primary_metric="brier" if target == "drop_10" else "mae",
        train=dict(
            n=len(train),
            first_year=train[0]["year"],
            last_year=train[-1]["year"],
            cutoff=cutoff,
            skipped_late=skipped,
            ranges=model["ranges"],
            positives=sum(r["y"] for r in train) if target == "drop_10" else None,
        ),
        diagnostics=data["diagnostics"],
        limitations=data["limitations"],
        scores=scores,
        annual=annual,
        rows=rows,
        reason_labels=data["reason_labels"],
    )
    return Experiment(report, model, data["sources"], train)


def run(options: training.Options) -> Experiment:
    return evaluate(training.build(options))


def scenario(experiment: Experiment, department: str, x: dict[str, float]) -> Data:
    """Apply the same fitted parameters to a complete, user-supplied feature vector."""
    if set(x) != set(experiment.model["features"]):
        raise ValueError("Utilisez exactement les variables du modèle.")
    for key, v in x.items():
        low, high = {
            "temp_c": (-90, 65),
            "temp_last_c": (-90, 65),
            "ndvi": (0, 1),
            "ndvi_delta": (-1, 1),
            "ph": (0, 14),
            "slope_deg": (0, 90),
            "elevation_m": (-500, 9000),
            "solar_kwh_m2_day": (0, 24),
            "soc_g_kg": (0, 1000),
        }.get(key, (0, 100) if key.endswith("_pct") else (0, 100000))
        if not low <= v <= high:
            raise ValueError(f"{key} doit être compris entre {low} et {high}.")
    if x["rain_last_mm"] > x["rain_mm"] + 1e-6:
        raise ValueError("La pluie du dernier mois dépasse le cumul.")
    return dict(
        version=experiment.report["version"],
        department=department,
        predictions=predict(experiment.model, department, x),
        outside=_outside(experiment.model, x),
    )


def bundle(experiment: Experiment) -> bytes:
    """Portable models and aligned audit files. No executable serialization."""
    report = experiment.report
    manifest = {k: v for k, v in report.items() if k != "rows"}
    fields = experiment.model["features"]
    train = [{**r, **r["x"]} for r in experiment.training_rows]
    audit = [
        {
            **r,
            **r["x"],
            **(r["predictions"] or {}),
            "eligible": int(r["eligible"]),
            "reasons": "|".join(r["reasons"]),
            "outside": "|".join(r["outside"]),
        }
        for r in report["rows"]
    ]
    keys = [
        "id",
        "department",
        "year",
        "split",
        "as_of",
        "observed_through",
        "eligible",
        "reasons",
        "actual",
        *METHODS,
        "outside",
        "small_area",
        "notice",
        "harvest_source",
        *fields,
    ]
    scores = [
        {"period": period, "model": method, **values}
        for period, group in {**report["scores"], **report["annual"]}.items()
        if group
        for method, values in group.items()
    ]
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:

        def save(name: str, raw: bytes) -> None:
            archive.writestr(ZipInfo(name), raw, compress_type=ZIP_DEFLATED)

        save("manifest.json", _json(manifest))
        save("model.json", _json(experiment.model))
        save("sources.json", _json(experiment.sources))
        save("train.csv", training._csv(["id", "department", "year", *fields, "y"], train))
        save("predictions.csv", training._csv(keys, audit))
        save("scores.csv", training._csv(list(scores[0]), scores))
        sample = next(r for r in report["rows"] if r["eligible"])
        save("example.json", _json(dict(department=sample["department"], x=sample["x"])))
    return out.getvalue()
