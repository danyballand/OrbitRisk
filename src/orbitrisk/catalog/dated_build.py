"""Rebuild July replays offline from versioned Sentinel-2, SYNOP and harvest inputs."""

import argparse
import hashlib
import json
from datetime import UTC, date
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import (
    dated,
    dated_assets,
    dated_collect,
    dated_rotation,
    dated_weather,
    harvest,
    season,
    season_build,
    season_collect,
    season_metrics,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import dated as replay
from orbitrisk.timeseries import fields, forecast, phenology_models

Data = dict[str, Any]
WINE = Path(__file__).with_name("dated_wine.json")


def versions(snapshot: harvest.Snapshot, *, check: bool = False) -> Data:
    """Bind the notice and HTTP version to the exact harvest workbook, never the filename alone."""
    wine = json.loads(WINE.read_bytes())
    result = {}
    for row in snapshot.records:
        if row.source in result:
            continue
        src = snapshot.sources[row.source]
        info = src.model_dump(mode="json") | dict(available=None)
        if row.crop == "wine":
            proof = wine[str(row.year)]
            stamp = parsedate_to_datetime(proof["last_modified"])
            if (
                stamp.tzinfo != UTC
                or not src.published
                or any(proof[k] != info[k] for k in ("url", "sha256", "published"))
                or proof["available"] != max(stamp.date(), src.published).isoformat()
            ):
                raise ValueError("Édition viticole non reconnue.")
            if check:
                with urlopen(src.url, timeout=30) as reply:
                    if (
                        hashlib.sha256(reply.read(1_000_001)).hexdigest() != src.sha256
                        or reply.headers["Last-Modified"] != proof["last_modified"]
                    ):
                        raise ValueError(f"Le fichier source de {row.year} a changé.")
            info.update(proof)
        result[row.source] = info
    return result


def measurements(archive: ZipFile, sources: Data) -> list[Data]:
    grids = season_collect.grids(fields=True)
    mask = np.ones((season_metrics.SIDE, season_metrics.SIDE), dtype=bool)
    weather = dated_weather.observations()
    sites = []
    for code, (name, _, _) in SITES.items():
        grid = grids[code, 2018]
        zones = dated_collect.windows(code, grid)
        seasons = []
        for year in YEARS:
            if grids[code, year] != grid:
                raise ValueError("La grille de référence a changé.")
            shots = []
            for half, item in sorted(dated_collect.selection(code, year, grid).items()):
                proof = dated_assets.evidence(item)
                if sources["images"].setdefault(item["id"], proof) != proof:
                    raise ValueError("Éditions STAC incompatibles.")
                measurements = []
                for pos, zone in enumerate(zones):
                    folder = dated_collect.folder(code, year, pos)
                    meta, bands = season_build.read_bands(
                        folder, zone | dict(year=year), 5, half, item
                    )
                    stats, bitmap = season_metrics.measure_maps(mask, **bands)
                    # No late pixels can be served at the historical endpoint.
                    key = None
                    if year in replay.YEARS and replay.known(
                        proof["available"], date.fromisoformat(proof["date"]), date(year, 7, 1)
                    ):
                        key = f"maps/{code}/{year}/{half}/{pos}"
                        save(archive, key, bitmap.tobytes())
                    measurements.append(
                        stats
                        | dict(
                            key=key,
                            sha256=hashlib.sha256(bitmap.tobytes()).hexdigest(),
                            bands_sha256={
                                k: hashlib.sha256(b.tobytes()).hexdigest() for k, b in bands.items()
                            },
                            calibration=meta["source"]["calibration"],
                        )
                    )
                shots.append(
                    dict(
                        half=half,
                        windows=measurements,
                        **{k: proof[k] for k in ("date", "available", "scene_id", "url")},
                    )
                )
            seasons.append(dict(year=year, shots=shots, weather=weather[f"{code}-{year}"]))
        sites.append(
            dict(code=code, name=name, region=fields.REGIONS[code], zones=zones, seasons=seasons)
        )
    return sites


def assemble(archive: ZipFile) -> None:
    import sklearn

    source, digest = harvest.load()
    versions_by_source = versions(source)
    sources: Data = dict(images={}, harvest=versions_by_source, harvest_sha256=digest)
    sites = measurements(archive, sources)
    common = {"sources.json": forecast._json(sources), "observations.json": forecast._json(sites)}
    for key, raw in common.items():
        save(archive, key, raw)
    for crop in get_args(harvest.Crop):
        data, folds = replay.replay(crop, sites, source, versions_by_source)
        rotation = dated_rotation.audit(crop, editions=sources["images"])
        files = {"folds.json": forecast._json(folds), "rotation.csv": csv_table(rotation)}
        for key, raw in files.items():
            save(archive, crop + "/" + key, raw)
        data.update(
            schema=1,
            crop=crop,
            years=replay.YEARS,
            legends=season.LEGENDS,
            files={k: hashlib.sha256(raw).hexdigest() for k, raw in (common | files).items()},
            policy=dict(
                month=5,
                issue="07-01",
                min_history=replay.MIN_HISTORY,
                hot_c=replay.HOT,
                decline=replay.DECLINE,
                lag=2,
                min_train=replay.MIN_TRAIN,
                min_clear=season_metrics.MIN_COVERAGE,
                min_cells=season_metrics.MIN_VALID,
                logistic_c=phenology_models.C,
                sklearn=sklearn.__version__,
                rpg_in_features=False,
                live=False,
            ),
        )
        save(archive, crop + ".json", forecast._json(data))
        print(crop, data["summary"], flush=True)


def build(output: Path = dated.SNAPSHOT, *, verify: bool = False) -> None:
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            assemble(archive)
        if verify:
            with ZipFile(output) as old, ZipFile(path) as new:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in old.namelist()
                ):
                    raise ValueError("Le rejeu diffère de l’édition archivée.")
        else:
            path.replace(output)
            dated.report.cache_clear()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument(
        "--check-wine", action="store_true", help="Revalider les 17 fichiers DGDDI en ligne."
    )
    args = cli.parse_args()
    if args.check_wine:
        versions(harvest.load()[0], check=True)
    build(verify=args.verify)
