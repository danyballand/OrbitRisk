"""Prepare the IO annual Sentinel-2 classification for Gironde in one 10 m grid."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

ROOT = Path("data/processed/landcover")
SOURCE = "https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02"
GRID = from_origin(637000, 5050000, 10, 10)
WIDTH = 12600
HEIGHT = 15400
YEARS = range(2017, 2024)


def verified_source(path: Path, year: int) -> dict[str, object]:
    info: dict[str, object] = json.loads(path.with_suffix(".json").read_bytes())
    if (
        info.get("year") != year
        or info.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest()
    ):
        raise ValueError(f"Classification fingerprint mismatch for {year}")
    return info


def prepare(year: int) -> None:
    from planetary_computer import sign

    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / f"{year}.tif"
    if path.exists() and path.with_suffix(".json").exists():
        verified_source(path, year)
        return
    urls = []
    data = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2"
    ):
        for zone in ("30T", "31T"):
            url = (
                "https://ai4edataeuwest.blob.core.windows.net/io-lulc/io-annual-lulc-v02/"
                f"{zone}_{year}0101-{year + 1}0101.tif"
            )
            urls.append(url)
            print(year, zone, flush=True)
            with (
                rasterio.open(sign(url)) as src,
                WarpedVRT(
                    src, crs="EPSG:32630", transform=GRID, width=WIDTH, height=HEIGHT, nodata=0
                ) as vrt,
            ):
                for top in range(0, HEIGHT, 1024):
                    target = data[top : top + 1024]
                    left = 0 if zone == "30T" else 8800
                    crop = vrt.read(1, window=((top, top + len(target)), (left, WIDTH)))
                    np.copyto(target[:, left:], crop, where=target[:, left:] == 0)
    if np.count_nonzero(data) < data.size // 2:
        raise ValueError("Incomplete classification")
    with rasterio.open(
        path.with_suffix(".tmp"),
        "w",
        driver="GTiff",
        width=WIDTH,
        height=HEIGHT,
        crs=32630,
        transform=GRID,
        count=1,
        dtype="uint8",
        tiled=True,
        compress="deflate",
        nodata=0,
    ) as dst:
        dst.write(data, 1)
    path.with_suffix(".tmp").replace(path)
    path.with_suffix(".json").write_text(
        json.dumps(
            dict(year=year, assets=urls, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        )
    )
    print(year, "ready", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", nargs="+", type=int, choices=YEARS, default=list(YEARS))
    for value in parser.parse_args().years:
        prepare(value)
