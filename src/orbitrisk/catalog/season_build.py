"""Rebuild the offline seasonal dataset from cached Sentinel-2 and packaged RPG masks."""

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from typing import Any, get_args
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import parcel_imagery, parcel_scenes, season, season_collect, season_metrics
from orbitrisk.catalog import training as environment
from orbitrisk.catalog.parcel_sites import YEARS
from orbitrisk.timeseries import forecast, season_backtest, training

Data = dict[str, Any]


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_bands(folder: Path, scene: Data, month: int, half: int, item: Data) -> tuple[Data, Data]:
    # An absent download is a build error, not a meteorological gap.
    with np.load(folder / f"{month}-{half}.npz", allow_pickle=False) as arrays:
        metadata = json.loads(str(arrays["metadata"].item()))
        bands = {k: arrays[k] for k in parcel_imagery._bands(True)}
    day = parcel_imagery._check(item, season=True)
    if (
        metadata["id"] != item["id"]
        or metadata["date"] != day.isoformat()
        or metadata["crs"] != scene["crs"]
        or metadata["transform"] != scene["transform"]
        or (day.year, day.month, 1 if day.day <= 15 else 2) != (scene["year"], month, half)
        or any(metadata["source"]["urls"][k] != item["assets"][k]["href"] for k in bands)
    ):
        raise ValueError(f"Acquisition différente du catalogue dans {folder}.")
    return metadata, bands


def _observation(
    archive: ZipFile,
    sources: Data,
    folder: Path,
    scene: Data,
    mask: season_metrics.Mask,
    crop: season.Crop,
    month: int,
    half: int,
    item: Data | None,
) -> Data:
    if item is None:
        return dict(
            half=half,
            date=None,
            scene_id=None,
            url=None,
            key=None,
            sha256=None,
            pixels=int(mask.sum()),
            valid_pixels=0,
            coverage_pct=None,
            ndvi=None,
            ndmi=None,
            status="missing",
        )
    metadata, bands = read_bands(folder, scene, month, half, item)
    summary, grids = season_metrics.measure_maps(mask, **bands)
    key = f"{crop}/{scene['image_key']}/{month}-{half}"
    raw = grids.tobytes()
    parcel_scenes.save(archive, key, raw)
    sources["images"][key] = {
        **metadata["source"],
        "id": item["id"],
        "date": metadata["date"],
        "bands_sha256": {k: _digest(v.tobytes()) for k, v in bands.items()},
    }
    return dict(
        half=half,
        date=metadata["date"],
        scene_id=item["id"],
        url=metadata["source"]["url"],
        key=key,
        sha256=_digest(raw),
        **summary,
    )


def _site(
    archive: ZipFile, masks: ZipFile, sources: Data, root: Path, crop: season.Crop, site: Data
) -> Data:
    code = site["department"]
    climate = environment.load().tables["weather"]
    history: dict[int, list[float]] = defaultdict(list)
    seasons = []
    for scene in sorted(site["scenes"], key=lambda r: r["year"]):
        year = scene["year"]
        if scene["image_key"] != f"{code}-{year}":
            raise ValueError("Le département et le masque RPG ne correspondent pas.")
        mask = season_metrics.mask(masks, scene, crop)
        folder = root / scene["image_key"]
        items = json.loads((folder / "index.json").read_bytes())
        slots = season_collect.select(items, year, scene)
        if not slots or len(slots) != len(items):
            raise ValueError(f"Catalogue incomplet ou incompatible dans {folder}.")
        months = []
        for m in season_collect.MONTHS:
            shots = [
                _observation(archive, sources, folder, scene, mask, crop, m, h, slots.get((m, h)))
                for h in (1, 2)
            ]
            record = climate[code, year, m]
            deficit = record["deficit"] if training._valid("weather", record) else None
            previous = history[m]
            delta = (
                round(deficit - mean(previous), 6)
                if deficit is not None and len(previous) >= 2
                else None
            )
            months.append(
                dict(
                    month=m,
                    shots=shots,
                    **season_metrics.monthly(shots),
                    deficit_mm=deficit,
                    deficit_delta_mm=delta,
                    deficit_baseline_years=len(previous),
                )
            )
            if deficit is not None:
                previous.append(deficit)
        left, top = scene["transform"][2::3]
        seasons.append(
            dict(
                year=year,
                crs=scene["crs"],
                transform=[20, 0, left, 0, -20, top],
                mask_sha256=scene["mask_sha256"],
                rpg_url=scene["rpg_url"],
                months=months,
            )
        )
    if [r["year"] for r in seasons] != list(YEARS):
        raise ValueError("Campagnes RPG incomplètes.")
    season_metrics.anomalies(seasons)
    return dict(
        code=code, name=site["name"], latitude=site["lat"], longitude=site["lon"], seasons=seasons
    )


def build(root: Path = season_collect.ROOT, output: Path = season.SNAPSHOT) -> None:
    with TemporaryDirectory(dir=output.parent) as directory:
        tmp = Path(directory) / "snapshot.zip"
        with ZipFile(tmp, "w") as archive, ZipFile(parcel_scenes.SNAPSHOT) as masks:
            origin = masks.read("sources.json")
            rpg = json.loads(origin)["scenes"]
            for crop in get_args(season.Crop):
                parent = parcel_scenes.report(crop)
                if parent["sources_sha256"] != _digest(origin):
                    raise ValueError("Provenance RPG incompatible.")
                codes = season_collect.PILOTS[crop]
                dataset = training.build(training.Options(crop=crop, features="weather"))
                sources = dict(
                    **dataset["sources"],
                    parcel_version=parent["version"],
                    attribution="Contains modified Copernicus Sentinel data (2018–2025), RPG.",
                    images={},
                    rpg={f"{c}-{y}": rpg[f"{c}-{y}"]["rpg"] for c in codes for y in YEARS},
                )
                by_code = {site["department"]: site for site in parent["sites"]}
                sites = [_site(archive, masks, sources, root, crop, by_code[c]) for c in codes]
                meta = forecast._json(sources)
                parcel_scenes.save(archive, f"{crop}/sources.json", meta)
                report = dict(
                    schema=1,
                    crop=crop,
                    sites=sites,
                    years=YEARS,
                    months=season_collect.MONTHS,
                    note=parent["note"],
                    legends=season.LEGENDS,
                    sources_sha256=_digest(meta),
                    backtest=season_backtest.evaluate(crop, sites),
                    policy=dict(
                        window_m=2560,
                        min_interior_ha_per_year=50 if crop == "wheat" else 25,
                        pixel_m=20,
                        min_pixels=season_metrics.MIN_VALID,
                        min_coverage_pct=100 * season_metrics.MIN_COVERAGE,
                        scl=[4, 5, 6],
                        ndvi="(B08−B04)/(B08+B04)",
                        ndmi="(B08−B11)/(B08+B11)",
                        frequency="Une scène par quinzaine, la moins nuageuse sur la tuile.",
                        baseline="Même mois, au moins deux campagnes antérieures depuis 2018.",
                        verified_historical_availability=False,
                    ),
                )
                parcel_scenes.save(archive, f"{crop}.json", forecast._json(report))
        tmp.replace(output)


if __name__ == "__main__":
    build()
