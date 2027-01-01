"""Rebuild the metropolitan spring experiment from local pinned editions."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from orbitrisk.catalog import (
    coverage,
    coverage_sites,
    coverage_weather,
    dated_build,
    harvest,
    spring,
    spring_weather,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import coverage as models
from orbitrisk.timeseries import dated, forecast, phenology_models
from orbitrisk.timeseries.spring import WEATHER


def build(output: Path = coverage.SNAPSHOT, *, verify: bool = False) -> None:
    import sklearn

    snapshot, digest = harvest.load()
    versions = dated_build.versions(snapshot)
    sites = coverage_sites.sites()
    weather = coverage_weather.observations()
    previous = spring.report("wine")
    result, folds, history = models.replay(sites, weather, snapshot, versions, previous)
    sources = dict(
        boundaries=coverage_sites.SOURCE,
        harvest_sha256=digest,
        harvest=versions,
        spring_sha256=previous["version"],
    )
    files = {
        "sources.json": sources,
        "weather.json": weather,
        "folds.json": folds,
        "training.json": history,
    }
    rules = dict(
        features=WEATHER,
        lag=2,
        minimum_train=dated.MIN_TRAIN,
        threshold=0.5,
        logistic_c=phenology_models.C,
        sklearn=sklearn.__version__,
        hot_c=spring_weather.HOT_C,
        min_rain=spring_weather.MIN_RAIN,
        minimum_area_subset=models.MIN_AREA,
        trajectory_weight=0.5,
        scenarios={
            k: dict(pilot_only=p, first_year=y, hold_stations=k == "isolated")
            for k, (p, y) in models.SCENARIOS.items()
        },
    )
    files["boundaries.geojson"] = coverage_sites.boundaries()
    hashes = {}
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            for name, obj in files.items():
                body = forecast._json(obj)
                hashes[name] = hashlib.sha256(body).hexdigest()
                save(archive, name, body)
            result.update(schema=1, crop="wine", years=models.YEARS, policy=rules, files=hashes)
            save(archive, "report.json", forecast._json(result))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive du réseau météo.")
        else:
            path.replace(output)
            coverage.report.cache_clear()
    print({k: v["n"] for k, v in result["summary"].items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer et vérifier sans remplacer.")
    build(verify=cli.parse_args().verify)
