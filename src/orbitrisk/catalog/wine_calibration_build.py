"""Reissue and calibrate the dated weather forecasts before joining final yields."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, wine_calendar, wine_calibration, wine_models
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, wine_recalibration, wine_validation


def build(output: Path = wine_calibration.SNAPSHOT, *, verify: bool = False) -> None:
    calendar = wine_calendar.report()
    key = "weather_folds.json"
    hashes = {
        key: calendar["files"][key],
        "boundaries.geojson": coverage.report()["files"]["boundaries.geojson"],
    }
    with ZipFile(wine_calendar.SNAPSHOT) as source:
        folds = json.loads(fields._verified(source, key, hashes[key]))
    predictions, audits = wine_recalibration.replay(folds)
    # Access to verification outcomes and earlier predictions starts here.
    reference = wine_models.report()
    if reference["calendar_sha256"] != calendar["version"]:
        raise ValueError("Éditions de prévision incompatibles.")
    result = wine_validation.compare(reference, predictions)
    raw = forecast._json(audits)
    hashes["adjustments.json"] = hashlib.sha256(raw).hexdigest()
    result.update(
        schema=1,
        crop="wine",
        years=reference["years"],
        horizons=reference["horizons"],
        models=wine_validation.MODELS,
        calendar_sha256=calendar["version"],
        models_sha256=reference["version"],
        files=hashes,
        policy=dict(
            lag_years=2,
            lag_months=2,
            drop_pct=10,
            panel="weather",
            min_cases=wine_recalibration.MIN_CASES,
            min_years=wine_recalibration.MIN_YEARS,
            penalty=wine_recalibration.PENALTY,
            exclude_both_regions=True,
        ),
    )
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            save(archive, "adjustments.json", raw)
            save(archive, "report.json", forecast._json(result))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive de calibration.")
        else:
            path.replace(output)
            wine_calibration.report.cache_clear()
    print(
        len(audits),
        "ajustements",
        len(predictions),
        "prévisions",
        sum(r["calibrated"] is not None for r in predictions),
        "corrections",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Vérifier sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
