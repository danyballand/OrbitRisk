"""Recompute the paired model comparison from the packaged wine-calendar folds."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, wine_calendar, wine_models
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast
from orbitrisk.timeseries import wine_decisions as decisions
from orbitrisk.timeseries import wine_models as models

Data = dict[str, Any]


def replay(source: Data) -> tuple[Data, list[Data]]:
    audit = []
    predictions: dict[str, list[Data]] = {}
    with ZipFile(wine_calendar.SNAPSHOT) as archive:
        for panel in decisions.PANELS:
            key = panel + "_folds.json"
            folds = json.loads(fields._verified(archive, key, source["files"][key]))
            predictions[panel] = []
            for fold in folds:
                batch, info = models.fit(fold, panel)
                predictions[panel].extend(batch)
                audit.append(info)
    # No final yields or forecasts from the earlier report are supplied to fit().
    result = decisions.compare(source, predictions)
    return result, audit


def build(output: Path = wine_models.SNAPSHOT, *, verify: bool = False) -> None:
    source = wine_calendar.report()
    result, audit = replay(source)
    raw = forecast._json(audit)
    hashes = {p + "_folds.json": source["files"][p + "_folds.json"] for p in decisions.PANELS}
    hashes["models.json"] = hashlib.sha256(raw).hexdigest()
    hashes["boundaries.geojson"] = coverage.report()["files"]["boundaries.geojson"]
    result.update(
        schema=1,
        crop="wine",
        years=source["years"],
        horizons=source["horizons"],
        thresholds=decisions.THRESHOLDS,
        models=models.METHODS,
        groups=models.GROUPS,
        calendar_sha256=source["version"],
        files=hashes,
        policy=dict(
            lag_years=2,
            lag_months=2,
            drop_pct=10,
            verified_rpg_version=False,
            reference_threshold=50,
            trained_threshold=False,
        ),
    )
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            save(archive, "models.json", raw)
            save(archive, "report.json", forecast._json(result))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive des seuils.")
        else:
            path.replace(output)
            wine_models.report.cache_clear()
    print(
        len(audit),
        "ajustements",
        {k: v["common"]["season"]["n"] for k, v in result["summary"].items()},
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
