"""Resumable May acquisition at fixed vineyard sites beyond the original pilot."""

import argparse
import gzip
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError

import numpy as np

from orbitrisk.catalog import dated_assets, parcel_imagery, parcel_rpg, season_collect

Data = dict[str, Any]
ROOT = Path(
    os.getenv("ORBITRISK_WINE_NETWORK_CACHE", Path.home() / "Library/Caches/OrbitRisk/wine-network")
)
YEARS = tuple(range(2018, 2026))

# One fixed 2.56 km window per department, independent of harvest outcomes.
SITES = {
    "02": ("Vallée de la Marne", 3.273, 48.990),
    "07": ("Sud Ardèche", 4.315, 44.423),
    "10": ("Côte des Bar", 4.451, 48.096),
    "13": ("Coteaux d’Aix", 5.408, 43.668),
    "16": ("Grande Champagne", -0.170, 45.576),
    "18": ("Sancerrois", 2.804, 47.344),
    "24": ("Monbazillac", 0.483, 44.794),
    "26": ("Tricastin", 4.840, 44.345),
    "39": ("Arbois", 5.762, 46.894),
    "41": ("Touraine de l’est", 1.316, 47.304),
    "44": ("Sèvre et Maine", -1.334, 47.141),
    "46": ("Vallée du Lot", 1.233, 44.494),
    "47": ("Côtes de Duras", 0.240, 44.708),
    "51": ("Marne champenoise", 3.750, 49.074),
    "58": ("Pouilly", 2.953, 47.307),
    "64": ("Jurançon", -0.409, 43.256),
    "67": ("Barr", 7.460, 48.391),
    "68": ("Riquewihr", 7.316, 48.160),
    "69": ("Beaujolais", 4.655, 46.131),
    "71": ("Mâconnais", 4.746, 46.294),
    "73": ("Combe de Savoie", 6.046, 45.498),
    "81": ("Gaillacois", 1.895, 43.946),
    "82": ("Coteaux du Quercy", 1.528, 44.224),
    "86": ("Haut-Poitou", 0.247, 46.744),
    "89": ("Chablisien", 3.771, 47.823),
}


# Keep the four revised centres separate from the initial mask survey.
def folder(code: str, year: int) -> Path:
    return ROOT / ("interiors" if code in ("02", "47", "51", "86") else "") / f"{code}-{year}"


def _write(path: Path, data: Data) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(
            gzip.compress(json.dumps(data, sort_keys=True, allow_nan=False).encode(), mtime=0)
        )
    Path(tmp.name).replace(path)


def read(path: Path) -> Data:
    data: Data = json.loads(gzip.decompress(path.read_bytes()))
    return data


def prepare(code: str, year: int) -> None:
    _, lon, lat = SITES[code]
    dest = folder(code, year)
    dest.mkdir(parents=True, exist_ok=True)
    mask = dest / "rpg.json.gz"
    if not mask.exists():
        _write(mask, parcel_rpg.fetch(lon, lat, year - 2, include_early=True))
    index = dest / "items.json.gz"
    if not index.exists():
        items = parcel_imagery.candidates(lon, lat, year)
        _write(index, dict(lon=lon, lat=lat, year=year, items=items))
    print("index", code, year, flush=True)


def grid(code: str) -> Data:
    _, lon, lat = SITES[code]
    # Near a UTM boundary, the adjacent zone covers the whole square in all campaigns.
    epsg = {"24": 32630, "47": 32630, "73": 32631, "86": 32630}.get(code, 32631 + int(lon // 6))
    x, y = parcel_imagery._projection(epsg).transform(lon, lat)
    return dict(
        crs=epsg,
        lon=lon,
        lat=lat,
        transform=[10, 0, round(x / 20) * 20 - 1280, 0, -10, round(y / 20) * 20 + 1280],
    )


def candidates(code: str, year: int) -> list[Data]:
    target = grid(code)
    source = read(folder(code, year) / "items.json.gz")
    if (source["lon"], source["lat"], source["year"]) != (target["lon"], target["lat"], year):
        raise ValueError("Centre ou campagne incompatible.")
    usable = []
    for item in source["items"]:
        try:
            dated_assets._urls(item)
            if parcel_imagery._check(item, season=True).year == year:
                usable.append(item)
        except (ValueError, TypeError, KeyError, IndexError):
            continue
    return [
        item
        for item in usable
        if item["properties"]["proj:epsg"] == target["crs"] and season_collect.covers(item, target)
    ]


def select(code: str, year: int) -> dict[tuple[int, int], Data]:
    return season_collect.select(candidates(code, year), year, grid(code))


def collect(code: str, year: int) -> None:
    import rasterio

    from orbitrisk.catalog import season_metrics, vine_masks

    dest = folder(code, year)
    target = grid(code)
    mask = read(dest / "rpg.json.gz")
    _, lon, lat = SITES[code]
    interior, _ = vine_masks._interiors(mask["parcels"], target)
    if int(interior.sum()) < season_metrics.MIN_VALID:
        print("sparse", code, year, int(interior.sum()), flush=True)
        return
    selected = select(code, year)
    for (_, half), item in sorted(selected.items()):
        file = dest / (item["id"] + ".npz")
        if file.exists():
            continue
        proof = dated_assets._fetch(item)
        if not dated_assets._version(item, proof)["available"]:
            raise ValueError("Édition Sentinel-2 inconnue.")
        transform = parcel_imagery._grid(item, lon, lat)
        if list(transform)[:6] != target["transform"]:
            raise ValueError("Grille Sentinel-2 incompatible.")
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_TIMEOUT="40",
            GDAL_HTTP_CONNECTTIMEOUT="6",
            GDAL_HTTP_MAX_RETRY="0",
            CPL_VSIL_CURL_USE_HEAD="NO",
        ):
            arrays: Data = {
                "0-" + k: parcel_imagery._band(
                    item["assets"][k]["href"],
                    target["crs"],
                    transform,
                    20 if k in ("scl", "swir16") else 10,
                )
                for k in dated_assets.BANDS
            }
        with NamedTemporaryFile(dir=dest, delete=False) as tmp:
            np.savez_compressed(tmp, proof=json.dumps(proof), **arrays)
        Path(tmp.name).replace(file)
        print(code, year, half, item["id"], flush=True)


def run(workers: int = 6) -> None:
    def process(code: str, year: int) -> None:
        prepare(code, year)
        collect(code, year)

    failed = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(process, code, y): (code, y) for y in reversed(YEARS) for code in SITES}
        for job in as_completed(jobs):
            try:
                job.result()
            except Exception as exc:
                if (isinstance(exc, HTTPError) and exc.code == 429) or "HTTP 429" in str(exc):
                    for task in jobs:
                        task.cancel()
                    raise
                print("Error", jobs[job], str(exc)[:155], flush=True)
                failed.append(jobs[job])
    if failed:
        raise SystemExit(f"Échecs à relancer {failed}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, default=6, choices=range(1, 11))
    run(cli.parse_args().workers)
