"""Replay the vineyard issue dates on verified daily observations and frozen training folds."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields, risk_weather, wine_calendar, wine_risks
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import dated, forecast, phenology_models, wine_hazards
from orbitrisk.timeseries import wine_risks as models

Data = dict[str, Any]


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def samples(weather: Data, years: list[int]) -> tuple[models.Lookup, Data]:
    lookup: models.Lookup = {}
    series: Data = {}
    for key, source in weather.items():
        station, year = source["station"], source["year"]
        if key != f"{station}-{year}":
            raise ValueError("Poste ou année SYNOP incompatible.")
        for h in risk_weather.HORIZONS:
            raw = risk_weather.project(station, year, h)
            if raw["station_available"] != source["station_available"] or any(
                ref["source"]["sha256"] != obs["sha256"]
                or ref["source"]["modified"] != obs["modified"]
                or ref["source"]["available"] != obs["available"]
                for ref, obs in zip(source["months"][: h - 4], raw["sources"], strict=True)
            ):
                raise ValueError("Versions SYNOP différentes de celles de la référence.")
            sample = wine_hazards.measure(raw)
            lookup[station, year, h] = dict(available=raw["available"], **sample)
            if year in years and sample["observed"] is not None:
                series[sample["observed"]["series_key"]] = [
                    {k: d[k] for k in ("date", "tmin_c", "tmax_c", "rain_mm")} for d in raw["days"]
                ]
    return lookup, series


def build(output: Path = wine_risks.SNAPSHOT, *, verify: bool = False) -> None:
    import sklearn

    source = wine_calendar.report()
    hashes = {k: source["files"][k] for k in ("weather.json", "weather_folds.json", "sources.json")}
    with ZipFile(wine_calendar.SNAPSHOT) as src:
        weather, folds = [
            json.loads(fields._verified(src, k, hashes[k]))
            for k in ("weather.json", "weather_folds.json")
        ]
    lookup, series = samples(weather, source["years"])
    stations = {s["code"]: s["station"] for s in source["sites"]}
    results, fits = models.replay(folds, lookup, stations)
    sites = models.join(source, lookup, results)
    audit = forecast._json(fits)
    features = forecast._json({f"{s}-{y}-{h}": v for (s, y, h), v in lookup.items()})
    hashes.update(
        {
            "boundaries.geojson": coverage.report()["files"]["boundaries.geojson"],
            "models.json": _digest(audit),
            "features.json": _digest(features),
            "risk_weather.zip": _digest(risk_weather.SNAPSHOT.read_bytes()),
        }
    )
    data = dict(
        schema=1,
        crop="wine",
        years=source["years"],
        horizons=source["horizons"],
        calendar_sha256=source["version"],
        files=hashes,
        sites=sites,
        series=series,
        models=wine_hazards.MODELS,
        groups=wine_hazards.GROUPS,
        **models.evaluate(sites),
        policy=dict(
            drop_pct=10,
            window_years=5,
            lag_years=2,
            lag_months=2,
            min_train=dated.MIN_TRAIN,
            C=phenology_models.C,
            sklearn=sklearn.__version__,
            minimum_coverage=wine_hazards.MIN_COVERAGE,
            heat_c=wine_hazards.HEAT_C,
            dry_mm=wine_hazards.DRY_MM,
            heavy_mm=wine_hazards.HEAVY_MM,
            rain_window=wine_hazards.WINDOW,
            exclude_shared_stations=True,
        ),
    )
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            save(archive, "features.json", features)
            save(archive, "models.json", audit)
            save(archive, "report.json", forecast._json(data))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec les résultats multirisques.")
        else:
            path.replace(output)
            wine_risks.report.cache_clear()
    print(data["summary"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
