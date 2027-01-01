"""Rebuild paired field observations from annual RPG masks and validated raw bands."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import (
    fields,
    harvest,
    parcel_scenes,
    season,
    season_build,
    season_collect,
    season_metrics,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.timeseries import alert_models, forecast, phenology_models, training
from orbitrisk.timeseries import fields as experiment
from orbitrisk.timeseries.reliability_models import REGION_NAMES

Data = dict[str, Any]
CROPS = get_args(harvest.Crop)
ZONE = np.ones((season_metrics.SIDE, season_metrics.SIDE), dtype=np.bool_)


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _missing(n: int) -> Data:
    return dict(pixels=n, valid_pixels=0, coverage_pct=None, ndvi=None, ndmi=None, status="missing")


def _measure(
    archive: ZipFile,
    folder: Path,
    scene: Data,
    masks: dict[harvest.Crop, season_metrics.Mask],
    month: int,
    half: int,
    item: Data | None,
    images: Data,
) -> dict[harvest.Crop, Data]:
    if item is None:
        return {
            crop: dict(
                half=half,
                date=None,
                scene_id=None,
                url=None,
                key=None,
                sha256=None,
                paired=False,
                zone=_missing(ZONE.size),
                crop=_missing(int(mask.sum())),
            )
            for crop, mask in masks.items()
        }
    metadata, bands = season_build.read_bands(folder, scene, month, half, item)
    zone, grids = season_metrics.measure_maps(ZONE, **bands)
    raw = grids.tobytes()
    key = f"images/{scene['image_key']}/{month}-{half}"
    save(archive, key, raw)
    images[key] = dict(
        **metadata["source"],
        id=item["id"],
        date=metadata["date"],
        bands_sha256={k: _digest(v.tobytes()) for k, v in bands.items()},
    )
    result = {}
    for crop, mask in masks.items():
        local = season_metrics.measure(mask, **bands)
        result[crop] = dict(
            half=half,
            date=metadata["date"],
            scene_id=item["id"],
            url=metadata["source"]["url"],
            key=key,
            sha256=_digest(raw),
            paired=local["status"] == zone["status"] == "ok",
            zone=zone,
            crop=local,
        )
    return result


def _season(
    archive: ZipFile,
    origin: ZipFile,
    root: Path,
    code: str,
    year: int,
    scenes: dict[harvest.Crop, Data],
    images: Data,
) -> dict[harvest.Crop, Data]:
    grid = next(iter(scenes.values()))
    key = f"{code}-{year}"
    folder = root / key
    items = json.loads((folder / "index.json").read_bytes())
    slots = season_collect.select(items, year, grid)
    if not slots or len(slots) != len(items):
        raise ValueError(f"{key} · catalogue incompatible ou incomplet.")
    masks = {}
    seasons: dict[harvest.Crop, Data] = {}
    for crop, scene in scenes.items():
        if (
            scene["image_key"] != key
            or scene["year"] != year
            or scene["crs"] != grid["crs"]
            or scene["transform"] != grid["transform"]
        ):
            raise ValueError("Grilles de cultures incompatibles.")
        mask = season_metrics.mask(origin, scene, crop)
        masks[crop] = mask
        mask_key = f"masks/{crop}/{key}"
        content = np.packbits(mask).tobytes()
        save(archive, mask_key, content)
        left, top = scene["transform"][2::3]
        seasons[crop] = dict(
            year=year,
            crs=scene["crs"],
            transform=[20, 0, left, 0, -20, top],
            pixels=int(mask.sum()),
            parcels=len(scene["parcels"]),
            mask_key=mask_key,
            mask_sha256=_digest(content),
            mask_10m_sha256=scene["mask_sha256"],
            rpg_url=scene["rpg_url"],
            months=[],
        )
    for month in experiment.MONTHS:
        shots = [
            _measure(archive, folder, grid, masks, month, h, slots.get((month, h)), images)
            for h in (1, 2)
        ]
        for crop in masks:
            pair = [s[crop] for s in shots]
            seasons[crop]["months"].append(
                dict(month=month, shots=pair, **experiment.paired_month(pair))
            )
    return seasons


def _write(
    archive: ZipFile, crop: harvest.Crop, sites: list[Data], images: Data, rpg: Data
) -> None:
    import sklearn

    parent = parcel_scenes.report(crop)
    summary, folds = experiment.evaluate(crop, sites)
    rows = training.build(training.Options(crop=crop, features="satellite"))
    selected = {
        shot["key"]
        for s in sites
        for y in s["seasons"]
        for m in y["months"]
        for shot in m["shots"]
        if shot["key"]
    }
    sources = dict(
        **rows["sources"],
        images={k: images[k] for k in sorted(selected)},
        parcel_version=parent["version"],
        attribution=parent["policy"]["attribution"],
        rpg={f"{s['code']}-{y}": rpg[f"{s['code']}-{y}"]["rpg"] for s in sites for y in YEARS},
        environment_sha256=rows["environment_sha256"],
        harvest_sha256=rows["harvest_sha256"],
    )
    files = {"sources.json": forecast._json(sources), "folds.json": forecast._json(folds)}
    for name, raw in files.items():
        save(archive, f"{crop}/{name}", raw)
    data = dict(
        schema=1,
        crop=crop,
        sites=sites,
        years=YEARS,
        months=experiment.MONTHS,
        regions=REGION_NAMES,
        legends=season.LEGENDS,
        note=parent["note"],
        summary=summary,
        methods=experiment.METHODS,
        sklearn_version=sklearn.__version__,
        files={k: _digest(v) for k, v in files.items()},
        policy=dict(
            target="drop_10",
            threshold=0.5,
            test_years=experiment.YEARS,
            lag=2,
            min_train=alert_models.MIN_TRAIN,
            min_train_years=2,
            logistic_c=phenology_models.C,
            resolution_m=20,
            border_m=10,
            window_m=2560,
            min_clear=season_metrics.MIN_COVERAGE,
            min_cells=season_metrics.MIN_VALID,
            scl=[4, 5, 6],
            mask_year="same_campaign",
            verified_historical_availability=False,
        ),
    )
    save(archive, f"{crop}.json", forecast._json(data))
    print(crop, len(sites), len(selected), [s["scores"]["n"] for s in summary], flush=True)


def _assemble(archive: ZipFile, root: Path) -> None:
    tables = {
        crop: {
            (s["department"], r["year"]): r
            for s in parcel_scenes.report(crop)["sites"]
            for r in s["scenes"]
        }
        for crop in CROPS
    }
    sites: dict[harvest.Crop, list[Data]] = {c: [] for c in CROPS}
    images: Data = {}
    with ZipFile(parcel_scenes.SNAPSHOT) as origin:
        metadata = origin.read("sources.json")
        if any(parcel_scenes.report(c)["sources_sha256"] != _digest(metadata) for c in CROPS):
            raise ValueError("Provenance des masques incompatible.")
        rpg = json.loads(metadata)["scenes"]
        for code, (name, lon, lat) in SITES.items():
            local: dict[harvest.Crop, Data] = {
                c: dict(
                    code=code,
                    name=name,
                    lon=lon,
                    lat=lat,
                    region=experiment.REGIONS[code],
                    seasons=[],
                )
                for c in CROPS
                if (code, YEARS[0]) in tables[c]
            }
            for year in YEARS:
                scenes = {c: tables[c][code, year] for c in local}
                for c, y in _season(archive, origin, root, code, year, scenes, images).items():
                    local[c]["seasons"].append(y)
            for c, site in local.items():
                sites[c].append(site)
            print(code, len(images), flush=True)
    for crop in CROPS:
        _write(archive, crop, sites[crop], images, rpg)


def build(
    root: Path = season_collect.ROOT, output: Path = fields.SNAPSHOT, *, verify: bool = False
) -> None:
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            _assemble(archive, root)
        if verify:
            with ZipFile(output) as old, ZipFile(path) as new:
                if new.namelist() != old.namelist():
                    raise ValueError("Contenu de l’archive incompatible.")
                for name in new.namelist():
                    if new.read(name) != old.read(name):
                        raise ValueError(f"Écart détecté dans {name}.")
        else:
            path.replace(output)
            fields.report.cache_clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    build(verify=parser.parse_args().verify)
