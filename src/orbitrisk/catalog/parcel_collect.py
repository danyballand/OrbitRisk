"""Resumable raw inputs for the agricultural parcel pilot. Network access is CLI-only."""

import argparse
import gzip
import json
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError
from zipfile import BadZipFile

import numpy as np
from numpy.typing import NDArray

from orbitrisk.catalog import parcel_imagery
from orbitrisk.catalog.parcel_sites import SITES, YEARS

ROOT = Path("data/cache/parcel-scenes")
Data = dict[str, Any]


def index(scene: Data) -> NDArray[np.float64]:
    """Accept clear vegetation, soil and water, without selecting on greenness."""
    red, nir, scl = (scene[k] for k in ("red", "nir", "scl"))
    valid = (
        np.isin(scl, [4, 5, 6])
        & np.isfinite(red)
        & np.isfinite(nir)
        & (red >= 0)
        & (nir >= 0)
        & (nir + red > 0)
    )
    out = np.full(red.shape, np.nan, dtype=np.float64)
    np.divide(nir - red, nir + red, where=valid, out=out)
    return out


def choose(lon: float, lat: float, year: int) -> Data:
    """First scene with 90% clear coverage, else best of up to four distinct days."""
    items = parcel_imagery.candidates(lon, lat, year)
    tried: dict[str, float] = {}
    best: Data | None = None
    for item in items:
        day = item["properties"]["datetime"][:10]
        if day in tried:
            continue
        try:
            scene = parcel_imagery.read(item, lon, lat)
        except ValueError:
            continue
        fraction = float(np.isfinite(index(scene)).mean())
        if not tried or fraction > max(tried.values()):
            best = scene
        tried[day] = fraction
        if fraction >= 0.9 or len(tried) >= 4:
            break
    if best is None:
        raise ValueError(f"Aucune image exploitable parmi {len(items)} scènes.")
    best["source"]["tested_days"] = tried
    return best


def _cached(file: Path, year: int, lon: float, lat: float) -> bool:
    if not file.is_file():
        return False
    try:
        if file.suffix == ".npz":
            with np.load(file, allow_pickle=False) as arrays:
                data = json.loads(str(arrays["metadata"].item()))
                shapes = {arrays[k].shape for k in ("red", "nir", "scl")}
                if len(shapes) != 1:
                    return False
        else:
            data = json.loads(gzip.decompress(file.read_bytes()))
            if not isinstance(data["parcels"], list) or data["source"]["year"] != year:
                return False
        return bool(data["centre"] == [lon, lat] and data["year"] == year)
    except (OSError, EOFError, ValueError, KeyError, TypeError, BadZipFile, zlib.error):
        return False


def collect(mode: str, department: str, year: int) -> None:
    name, lon, lat = SITES[department]
    dest = ROOT / f"{department}-{year}"
    dest.mkdir(exist_ok=True, parents=True)
    file = dest / ("image.npz" if mode == "image" else "rpg.json.gz")
    if _cached(file, year, lon, lat):
        return
    if mode == "image":
        data = choose(lon, lat, year)
        arrays = {k: data.pop(k) for k in ("red", "nir", "scl")}
        data["transform"] = list(data["transform"])[:6]
    else:
        from orbitrisk.catalog import parcel_rpg

        data = parcel_rpg.fetch(lon, lat, year)
    payload = json.dumps(dict(**data, centre=[lon, lat], year=year, name=name), allow_nan=False)
    with NamedTemporaryFile(dir=dest, delete=False) as tmp:
        if mode == "image":
            np.savez_compressed(tmp, metadata=payload, **arrays)
        else:
            tmp.write(gzip.compress(payload.encode(), mtime=0))
    Path(tmp.name).replace(file)
    print(mode, department, year, data.get("id", len(data.get("parcels", []))), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["image", "rpg"])
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 13))
    args = parser.parse_args()
    failed = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(collect, args.source, k, y): (k, y) for y in reversed(YEARS) for k in SITES
        }
        for task in as_completed(futures):
            try:
                task.result()
            except Exception as exc:
                if isinstance(exc, HTTPError) and exc.code == 429:
                    for f in futures:
                        f.cancel()
                    raise
                failed.append(futures[task])
                print("ERROR", futures[task], str(exc)[:240], flush=True)
    if failed:
        raise SystemExit(f"Échecs à relancer : {failed}")


if __name__ == "__main__":
    main()
