"""Collect two fixed neighbouring Sentinel-2 windows on the same scenes as Fields."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError

import numpy as np

from orbitrisk.catalog import parcel_imagery as imagery
from orbitrisk.catalog import season_collect
from orbitrisk.catalog.parcel_sites import SITES, YEARS

Data = dict[str, Any]
ROOT = Path(os.getenv("ORBITRISK_DATED_CACHE", "data/cache/dated-series"))
# Offsets in metres from the fixed pilot centre, in the original UTM grid.
# Keep the entire footprint inside the department and away from tile edges.
EAST, WEST, NORTH, SOUTH = (10000, 0), (-10000, 0), (0, 10000), (0, -10000)
OFFSETS = {
    "45": (EAST, SOUTH),
    "41": (WEST, (6000, 0)),
    "91": (EAST, NORTH),
    "89": (WEST, SOUTH),
    "86": (EAST, (0, 6000)),
    "68": (WEST, NORTH),
    "29": (WEST, SOUTH),
    "33": (WEST, NORTH),
    "30": (NORTH, SOUTH),
    "17": (WEST, SOUTH),
    "49": (NORTH, SOUTH),
}


def windows(code: str, grid: Data) -> list[Data]:
    epsg = grid["crs"]
    transform = grid["transform"]
    result = []
    for dx, dy in ((0, 0), *OFFSETS.get(code, (EAST, WEST))):
        left, top = transform[2] + dx, transform[5] + dy
        lon, lat = imagery._projection(epsg).transform(left + 1280, top - 1280, direction="INVERSE")
        result.append(
            dict(lon=lon, lat=lat, dx=dx, dy=dy, crs=epsg, transform=[10, 0, left, 0, -10, top])
        )
    return result


def selection(code: str, year: int, grid: Data) -> dict[int, Data]:
    items = json.loads((season_collect.ROOT / f"{code}-{year}" / "index.json").read_bytes())
    slots = season_collect.select(items, year, grid)
    return {half: slots[(5, half)] for half in (1, 2) if (5, half) in slots}


def folder(code: str, year: int, pos: int) -> Path:
    if pos == 0:
        return season_collect.ROOT / f"{code}-{year}"
    dx, dy = OFFSETS.get(code, (EAST, WEST))[pos - 1]
    return ROOT / f"{code}-{year}-{dx}-{dy}"


def collect(
    code: str,
    year: int,
    grid: Data,
    half: int,
    item: Data,
    *,
    month: int = 5,
    positions: tuple[int, ...] = (1, 2),
) -> None:
    for pos, w in enumerate(windows(code, grid)[1:], 1):
        if pos not in positions:
            continue
        dest = folder(code, year, pos)
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / f"{month}-{half}.npz"
        if season_collect._cached(path, item, w):
            continue
        if not season_collect.covers(item, w):
            raise ValueError(f"{code} {year} {pos} hors de la tuile.")
        scene = imagery.read(item, w["lon"], w["lat"], season=True)
        scene["transform"] = list(scene["transform"])[:6]
        if any(scene[k] != w[k] for k in ("crs", "transform")):
            raise ValueError("Grille de la zone voisine incompatible.")
        arrays = {k: scene.pop(k) for k in imagery._bands(True)}
        with NamedTemporaryFile(dir=dest, delete=False) as tmp:
            np.savez_compressed(tmp, metadata=json.dumps(scene, allow_nan=False), **arrays)
        Path(tmp.name).replace(path)
        print(code, year, month, half, pos, item["id"], flush=True)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, default=4, choices=range(1, 17))
    args = cli.parse_args()
    grids = season_collect.grids(fields=True)
    failed = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {
            pool.submit(collect, code, y, grids[code, y], h, item): (code, y, h)
            for y in reversed(YEARS)
            for code in SITES
            for h, item in selection(code, y, grids[code, y]).items()
        }
        for job in as_completed(jobs):
            try:
                job.result()
            except Exception as exc:
                if isinstance(exc, HTTPError) and exc.code == 429:
                    for pending in jobs:
                        pending.cancel()
                    raise
                failed.append(jobs[job])
                print("ERROR", jobs[job], str(exc)[:280], flush=True)
    if failed:
        raise SystemExit(f"Échecs à relancer {failed}")
    print("DONE", len(jobs), flush=True)


if __name__ == "__main__":
    main()
