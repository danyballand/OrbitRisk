"""Cache the six summer subsets selected by the V2 pilot, never signed URLs."""

import argparse
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import odc.stac

from orbitrisk.batch.manifest import load_aoi_batch_manifest
from orbitrisk.batch.requests import resolve_aoi_feature
from orbitrisk.config import Settings
from orbitrisk.engine import prepare_raster_job
from orbitrisk.geo.aoi import prepare_aoi
from orbitrisk.providers.planetary_computer_client import (
    PlanetaryComputerProvider,
    _sample_evenly,
)

MANIFEST = Path("examples/rpg_2023_vineyard_candidate_manifest.json")


def collect(entry, year, folder, manifest):
    name = f"{entry.aoi_id}-{year}"
    output = folder / f"{name}.npz"
    if output.exists():
        return
    aoi = resolve_aoi_feature(entry, base_dir=MANIFEST.parent)
    prepared = prepare_aoi(
        aoi.model_dump(),
        source_crs=entry.crs,
        negative_buffer_m=(entry.masking or manifest.masking).negative_buffer_m,
    )
    job = prepare_raster_job(
        prepared,
        date_start=date(year, 6, 1),
        date_end=date(year, 8, 31),
        resolution_m=entry.resolution_m or manifest.resolution_m,
        max_cloud_cover_pct=100.0,
    )
    pc = PlanetaryComputerProvider(Settings(_env_file=None))
    log = folder / f"{name}.errors"
    stage = "catalog"
    try:
        # Same allocation as max_items=40 for four summers, before filtering the target.
        items = _sample_evenly(pc.search_items(job.query), 10)
        if not items:
            np.savez(output, ids=np.array([], dtype=str))
            print(name, "empty", flush=True)
            return
        stage = "image"
        cube = odc.stac.load(
            pc.sign_items(items),
            bands=["B08", "B11", "SCL"],
            geobox=job.grid.to_odc_geobox(),
            pool=4,
            fail_on_error=True,
        )
        tmp = output.with_suffix(".tmp.npz")
        np.savez_compressed(
            tmp,
            ids=[i.id for i in items],
            time=cube.time.values,
            **{b: cube[b].values for b in ("B08", "B11", "SCL")},
        )
        tmp.replace(output)
        print(name, len(items), cube.sizes["time"], flush=True)
    except Exception as exc:
        # Keep the stage and exception class, not a URL containing a SAS token.
        with log.open("a") as out:
            print(stage, type(exc).__name__, file=out)
        print(name, stage, type(exc).__name__, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    logging.getLogger("rasterio").setLevel(logging.CRITICAL)
    logging.getLogger("odc").setLevel(logging.CRITICAL)
    manifest = load_aoi_batch_manifest(MANIFEST)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = [
            pool.submit(collect, entry, year, args.folder, manifest)
            for entry in manifest.aois
            for year in range(2018, 2024)
        ]
        for task in tasks:
            task.result()


if __name__ == "__main__":
    main()
