"""Resumable, CLI-only collection of two Sentinel-2 windows per month."""

import argparse
import json
import os
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError
from zipfile import BadZipFile, ZipFile

import numpy as np

from orbitrisk.catalog import harvest
from orbitrisk.catalog import parcel_imagery as imagery
from orbitrisk.catalog.parcel_sites import SITES, YEARS

ROOT = Path(os.getenv("ORBITRISK_SERIES_CACHE", "data/cache/parcel-series"))
MONTHS = tuple(range(3, 9))
PILOTS = {
    "wheat": (
        "28",
        "45",
        "41",
        "77",
        "91",
        "80",
        "02",
        "60",
        "62",
        "59",
        "51",
        "10",
        "86",
        "79",
        "67",
    ),
    "wine": ("33", "34", "11", "30", "84", "17", "32", "37"),
}
Row = dict[str, Any]


def covers(item: Row, grid: Row) -> bool:
    """Geographic bounding boxes can include slivers outside a projected tile."""
    left, top = grid["transform"][2::3]
    side = 10 * imagery.SIZE
    for key in imagery._bands(True):
        asset = item["assets"][key]
        dx, a, west, b, dy, north = asset["proj:transform"][:6]
        height, width = asset["proj:shape"]
        expected = 20 if key in ("swir16", "scl") else 10
        if (
            (dx, a, b, dy) != (expected, 0, 0, -expected)
            or not west <= left <= west + dx * width - side
            or not north + dy * height + side <= top <= north
        ):
            return False
    return True


def select(items: list[Row], year: int, grid: Row) -> dict[tuple[int, int], Row]:
    """Lowest tile cloud fraction in each half, ties closest to its centre then ID."""
    best: dict[tuple[int, int], Row] = {}
    ranks: dict[tuple[int, int], tuple[float, int, str]] = {}
    for item in items:
        props = item["properties"]
        day = date.fromisoformat(props["datetime"][:10])
        if (
            props["proj:epsg"] != grid["crs"]
            or day.year != year
            or day.month not in MONTHS
            or not covers(item, grid)
        ):
            continue
        half = 1 if day.day <= 15 else 2
        slot = (day.month, half)
        rank = (props["eo:cloud_cover"], abs(day.day - (8 if half == 1 else 23)), item["id"])
        if slot not in ranks or rank < ranks[slot]:
            best[slot] = item
            ranks[slot] = rank
    return best


def grids(*, fields: bool = False) -> dict[tuple[str, int], Row]:
    result: dict[tuple[str, int], Row] = {}
    with ZipFile(Path(__file__).with_name("parcel_scenes.zip")) as z:
        for crop in harvest.LABELS if fields else PILOTS:
            for site in json.loads(z.read(f"{crop}.json"))["sites"]:
                code = site["department"]
                if fields or code in PILOTS[crop]:
                    for scene in site["scenes"]:
                        grid = {k: scene[k] for k in ("crs", "transform")}
                        if result.setdefault((code, scene["year"]), grid) != grid:
                            raise ValueError(f"{code} · grilles de parcelles incompatibles.")
    if fields and set(result) != {(code, year) for code in SITES for year in YEARS}:
        raise ValueError("Grilles de parcelles incomplètes.")
    return result


def _cached(file: Path, item: Row, grid: Row) -> bool:
    if not file.is_file():
        return False
    try:
        with np.load(file, allow_pickle=False) as arrays:
            meta = json.loads(str(arrays["metadata"].item()))
            return (
                meta["id"] == item["id"]
                and meta["date"] == item["properties"]["datetime"][:10]
                and all(meta[k] == grid[k] for k in ("crs", "transform"))
                and all(
                    meta["source"]["urls"][k] == item["assets"][k]["href"]
                    and arrays[k].shape == (imagery.SIZE, imagery.SIZE)
                    for k in imagery._bands(True)
                )
            )
    except (OSError, EOFError, ValueError, KeyError, TypeError, BadZipFile, zlib.error):
        return False


def collect(code: str, year: int, grid: Row, *, months: tuple[int, ...] = MONTHS) -> None:
    _, lon, lat = SITES[code]
    dest = ROOT / f"{code}-{year}"
    dest.mkdir(parents=True, exist_ok=True)
    index = dest / "index.json"
    try:
        cached = json.loads(index.read_bytes())
        slots = select(cached, year, grid)
        if len(slots) != len(cached):
            slots = {}
    except (OSError, ValueError, TypeError, KeyError):
        slots = {}
    if not slots:
        items = imagery.candidates(lon, lat, year, season=True)
        slots = select(items, year, grid)
        if not slots:
            raise ValueError("Aucune scène compatible sur la saison.")
        with NamedTemporaryFile(dir=dest, delete=False) as tmp:
            tmp.write(json.dumps(list(slots.values()), allow_nan=False).encode())
        Path(tmp.name).replace(index)
    for (month, half), item in sorted(slots.items()):
        if month not in months:
            continue
        file = dest / f"{month}-{half}.npz"
        if _cached(file, item, grid):
            continue
        scene = imagery.read(item, lon, lat, season=True)
        scene["transform"] = list(scene["transform"])[:6]
        if any(scene[k] != v for k, v in grid.items()):
            raise ValueError("Grille différente du masque RPG.")
        arrays = {k: scene.pop(k) for k in imagery._bands(True)}
        with NamedTemporaryFile(dir=dest, delete=False) as tmp:
            np.savez_compressed(tmp, metadata=json.dumps(scene, allow_nan=False), **arrays)
        Path(tmp.name).replace(file)
        print(code, year, month, half, scene["id"], flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 17))
    parser.add_argument(
        "--fields", action="store_true", help="Les 30 sites de Cultures de mars à juin."
    )
    args = parser.parse_args()
    grid = grids(fields=args.fields)
    months = (3, 4, 5, 6) if args.fields else MONTHS
    failed = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(collect, code, y, grid[code, y], months=months): (code, y)
            for code, y in sorted(grid, key=lambda k: (-k[1], k[0]))
        }
        for job in as_completed(futures):
            try:
                job.result()
            except Exception as exc:
                if isinstance(exc, HTTPError) and exc.code == 429:
                    for pending in futures:
                        pending.cancel()
                    raise
                failed.append(futures[job])
                print("ERROR", futures[job], str(exc)[:280], flush=True)
    if failed:
        raise SystemExit(f"Échecs à relancer {failed}")


if __name__ == "__main__":
    main()
