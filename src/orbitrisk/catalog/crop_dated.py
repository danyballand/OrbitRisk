"""Refit the new estimators on exactly the inputs and eligible issues of phase 46."""

import json
from math import isclose
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import fields, wine_network, wine_risks
from orbitrisk.timeseries import crop_comparison as compare
from orbitrisk.timeseries import wine_network as original

Data = dict[str, Any]


def calculate() -> tuple[list[Data], list[Data]]:
    source = wine_network.report()
    keys = source["models"]["dated"]
    with ZipFile(wine_network.SNAPSHOT) as archive, ZipFile(wine_risks.SNAPSHOT) as weather:
        folds, models, sentinel, samples = (
            json.loads(fields._verified(z, name, source["files"][name]))
            for z, name in (
                (archive, "folds.json"),
                (archive, "models.json"),
                (archive, "sentinel.json"),
                (weather, "features.json"),
            )
        )
    audits = []
    pending = {}
    for model in models:
        if model["panel"] != "dated" or not model["models"]:
            continue
        fold = folds[model["fold"]]
        date, region = model["as_of"], model["region"]
        year = int(date[:4])
        if (fold["as_of"], fold["region"]) != (date, region) or date != f"{year}-07-01":
            raise ValueError("Échéance viticole incompatible.")
        inputs: dict[str, list[Data]] = {"train": [], "test": []}
        for part, target in inputs.items():
            for i in model[part + "_indices"]:
                r = fold[part][i]
                code, station, y = r["department"], r["station"], r["year"]
                shot = sentinel[f"{code}-{y}-{date}"]
                sample = samples[f"{station}-{y}-7"]
                if (
                    max(r["available"], shot["available"], sample["available"]) >= date
                    or shot["mask_year"] != y - 2
                    or (part == "train" and station in model["excluded_stations"])
                    or (part == "test" and ("y" in r or "actual" in r))
                ):
                    raise ValueError("Contamination temporelle ou station partagée.")
                x = sample["observed"]["x"] | shot["x"]
                target.append(dict(department=code, year=y, station=station, x=x))
                if part == "train":
                    target[-1]["y"] = r["y"]
        predictions, audit = compare.fit(
            region,
            year,
            inputs["train"],
            inputs["test"],
            tuple(keys["multi"]),
            tuple(keys["satellite"]),
        )
        audits.append(audit | dict(inputs=inputs, excluded_stations=model["excluded_stations"]))
        for code, p in predictions.items():
            if (code, year) in pending:
                raise ValueError("Double prévision datée.")
            pending[code, year] = compare.issue(audit, p, None)

    roster = []
    for r in original.rows(source["sites"], "dated"):
        if r["probabilities"] is None:
            continue
        row = pending.pop((r["department"], r["year"]))
        for old, new in (
            ("frequency", "frequency"),
            ("multi", "weather"),
            ("satellite", "logistic"),
        ):
            if not isclose(
                r["probabilities"][old], row["probabilities"][new], abs_tol=1e-12, rel_tol=0
            ):
                raise ValueError("La prévision de référence de la phase 46 a changé.")
        roster.append(
            {k: r[k] for k in ("department", "region", "station", "year", "actual", "change_pct")}
            | row
        )
    if pending:
        raise ValueError("Pronostic en dehors du panel de référence.")
    return roster, audits
