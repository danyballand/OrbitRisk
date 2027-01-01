"""Reissue matched local forecasts from archived editions and score spatial pairs."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, wine_calendar, wine_local, wine_models
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, wine_local_models, wine_neighbors


def build(output: Path = wine_local.SNAPSHOT, *, verify: bool = False) -> None:
    calendar = wine_calendar.report()
    hashes = {k: calendar["files"][k] for k in ("weather_folds.json", "weather.json")}
    with ZipFile(wine_calendar.SNAPSHOT) as source:
        inputs = {k: json.loads(fields._verified(source, k, v)) for k, v in hashes.items()}
    predictions, audits = wine_local_models.replay(
        inputs["weather_folds.json"], inputs["weather.json"]
    )
    reference = wine_models.report()
    if reference["calendar_sha256"] != calendar["version"]:
        raise ValueError("Éditions météo incompatibles.")
    result = wine_neighbors.compare(reference, predictions)
    raw = forecast._json(audits)
    hashes["models.json"] = hashlib.sha256(raw).hexdigest()
    hashes["boundaries.geojson"] = coverage.report()["files"]["boundaries.geojson"]
    for path in wine_local.RETROSPECTIVE:
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    result.update(
        schema=1,
        crop="wine",
        years=reference["years"],
        horizons=reference["horizons"],
        models={p: list(models) for p, models in wine_local_models.MODELS.items()},
        features=wine_local_models.MODELS,
        calendar_sha256=calendar["version"],
        models_sha256=reference["version"],
        files=hashes,
        radius_km=wine_neighbors.RADIUS_KM,
        policy=dict(
            lag_years=2,
            lag_months=2,
            drop_pct=10,
            window=5,
            min_history=3,
            same_station_excluded=True,
            tie_tolerance=wine_neighbors.EPSILON,
            retrospective=["extended"],
            sensitivity_km=wine_neighbors.SENSITIVITY_KM,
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
                    raise ValueError("Écart avec l’archive des comparaisons locales.")
        else:
            path.replace(output)
            wine_local.report.cache_clear()
    print(
        len(audits),
        "ajustements",
        len(predictions),
        "cas météo",
        {k: [v["pairs"] for v in group] for k, group in result["summary"].items()},
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Vérifier sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
