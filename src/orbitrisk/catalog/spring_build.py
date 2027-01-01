"""Reproduce the spring backtest with no network calls and no duplicate raster archive."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import (
    dated_assets,
    dated_build,
    fields,
    harvest,
    season,
    season_build,
    season_collect,
    season_metrics,
    spring,
    spring_weather,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.timeseries import dated, forecast, phenology_models
from orbitrisk.timeseries import spring as models

Data = dict[str, Any]


def _check_bands(folder: Path, grid: Data, year: int, month: int, shot: Data, item: Data) -> None:
    _, bands = season_build.read_bands(folder, grid | dict(year=year), month, shot["half"], item)
    mask = np.ones((season_metrics.SIDE, season_metrics.SIDE), dtype=bool)
    stats, pixels = season_metrics.measure_maps(mask, **bands)
    if stats != shot["zone"] or hashlib.sha256(pixels.tobytes()).hexdigest() != shot["sha256"]:
        raise ValueError(f"Mesures différentes des bandes Sentinel-2 pour {item['id']}.")


def _windows(
    site: Data,
    grids: dict[tuple[str, int], Data],
    weather: Data,
    sources: Data,
    archive: ZipFile,
    verify: bool,
) -> Data:
    code = site["code"]
    grid = grids[code, 2018]
    seasons = []
    for y in site["seasons"]:
        year = y["year"]
        if (
            grids[code, year] != grid
            or y["crs"] != grid["crs"]
            or y["transform"] != [20, 0, grid["transform"][2], 0, -20, grid["transform"][5]]
        ):
            raise ValueError("Grille Sentinel-2 différente de celle du site central.")
        folder = season_collect.ROOT / f"{code}-{year}"
        items = json.loads((folder / "index.json").read_bytes())
        slots = season_collect.select(items, year, grid)
        if not slots or len(slots) != len(items):
            raise ValueError("Index Sentinel-2 incohérent.")
        months = []
        for month in y["months"]:
            m = month["month"]
            if m not in models.MONTHS:
                continue
            shots = []
            for shot in month["shots"]:
                item = slots.get((m, shot["half"]))
                if (item and item["id"]) != shot["scene_id"]:
                    raise ValueError("Acquisition différente de la série géographique.")
                available = None
                if item:
                    proof = dated_assets.evidence(item, month=m)
                    if (
                        sources["images"].setdefault(item["id"], proof) != proof
                        or proof["date"] != shot["date"]
                        or proof["url"] != shot["url"]
                    ):
                        raise ValueError("Versions de l’image incompatibles.")
                    available = proof["available"]
                    if not available:
                        raise ValueError(
                            "Cache des versions incomplet. Exécuter dated_assets --spring."
                        )
                    fields._grid(archive, shot)
                    if verify:
                        _check_bands(folder, grid, year, m, shot, item)
                # Same square for all crops. Ignore RPG masks and paired flags.
                shots.append(
                    shot["zone"]
                    | dict(
                        available=available,
                        **{
                            k: shot[k] for k in ("half", "date", "scene_id", "key", "sha256", "url")
                        },
                    )
                )
            months.append(dict(month=m, shots=shots))
        seasons.append(dict(year=year, months=months, weather=weather[f"{code}-{year}"]))
    return {k: site[k] for k in ("code", "name", "region", "lon", "lat")} | dict(
        seasons=seasons, crs=site["seasons"][0]["crs"], transform=site["seasons"][0]["transform"]
    )


def inputs(*, verify: bool = False) -> tuple[list[Data], Data]:
    source, digest = harvest.load()
    versions = dated_build.versions(source)
    weather = spring_weather.observations()
    grids = season_collect.grids(fields=True)
    by_code: dict[str, Data] = {}
    sources: Data = dict(images={}, fields={}, harvest=versions, harvest_sha256=digest)
    for crop in get_args(harvest.Crop):
        data = fields.report(crop)
        sources["fields"][crop] = data["version"]
        for s in data["sites"]:
            by_code.setdefault(s["code"], s)
    if by_code.keys() != SITES.keys() or set(grids) != {(code, y) for code in SITES for y in YEARS}:
        raise ValueError("Emprises du pilote incomplètes.")
    with ZipFile(fields.SNAPSHOT) as archive:
        sites = [
            _windows(by_code[code], grids, weather, sources, archive, verify) for code in SITES
        ]
    return sites, sources


def assemble(archive: ZipFile, *, verify: bool = False) -> None:
    import sklearn

    sites, sources = inputs(verify=verify)
    source, _ = harvest.load()
    common = {"observations.json": forecast._json(sites), "sources.json": forecast._json(sources)}
    for name, raw in common.items():
        save(archive, name, raw)
    for crop in get_args(harvest.Crop):
        report, folds = models.replay(crop, sites, source, sources["harvest"])
        files = {"folds.json": forecast._json(folds)}
        if crop == "wine":
            alt, alt_folds = models.replay(crop, sites, source, sources["harvest"], strict=True)
            files["complete_rain.json"] = forecast._json(alt | dict(folds=alt_folds))
        for key, raw in files.items():
            save(archive, f"{crop}/{key}", raw)
        report.update(
            schema=1,
            crop=crop,
            legends=season.LEGENDS,
            years=models.YEARS,
            files={name: hashlib.sha256(raw).hexdigest() for name, raw in (common | files).items()},
            policy=dict(
                hot_c=spring_weather.HOT_C,
                min_rain=spring_weather.MIN_RAIN,
                min_train=dated.MIN_TRAIN,
                lag=2,
                threshold=0.5,
                models=models.PANELS,
                logistic_c=phenology_models.C,
                sklearn=sklearn.__version__,
                min_clear=season_metrics.MIN_COVERAGE,
                min_cells=season_metrics.MIN_VALID,
            ),
        )
        save(archive, crop + ".json", forecast._json(report))
        print(crop, {k: r["n"] for k, r in report["summary"].items()}, flush=True)


def build(output: Path = spring.SNAPSHOT, *, verify: bool = False) -> None:
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            assemble(archive, verify=verify)
        if verify:
            with ZipFile(output) as old, ZipFile(path) as new:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in old.namelist()
                ):
                    raise ValueError("Écart avec l’archive du printemps.")
        else:
            path.replace(output)
            spring.report.cache_clear()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--verify",
        action="store_true",
        help="Recalculer aussi les indices depuis les bandes brutes.",
    )
    build(verify=cli.parse_args().verify)
