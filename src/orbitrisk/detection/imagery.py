"""Reproducible, small BD ORTHO pilot mosaics in Web Mercator."""

import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

import numpy as np
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

ROOT = Path("data/raw/orthophotos")
PITCH = 40075016.68557849 / (2**19 * 256)
ORIGIN = 20037508.342789244
BLOCKS = {
    "homes": (261182, 188928),
    "east": (261188, 188928),
    "gardens": (261176, 188928),
    "west": (261170, 188916),
    "north": (261182, 188910),
    "train": (261176, 188916),
    "test": (261182, 188916),
    "south": (261182, 188922),
}
SIZE = 6


def tile(year: int, x: int, y: int) -> Path:
    dest = ROOT / str(year) / f"{x}-{y}.jpg"
    if not dest.exists():
        url = (
            "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&"
            f"LAYER=ORTHOIMAGERY.ORTHOPHOTOS{year}&STYLE=normal&TILEMATRIXSET=PM&"
            f"TILEMATRIX=19&TILEROW={y}&TILECOL={x}&FORMAT=image/jpeg"
        )
        with urlopen(url, timeout=30) as response:
            data = response.read(1_000_000)
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            raise ValueError(f"Invalid source tile {x}/{y}")
        with NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(dest)
        time.sleep(0.13)
    return dest


def fetch(year: int, block: str) -> Path:
    x, y = BLOCKS[block]
    dest = ROOT / str(year) / f"{block}.tif"
    dest.parent.mkdir(parents=True, exist_ok=True)
    offsets = [(i, j) for j in range(SIZE) for i in range(SIZE)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        paths = list(pool.map(lambda p: tile(year, x + p[0], y + p[1]), offsets))
    transform = from_origin(x * 256 * PITCH - ORIGIN, ORIGIN - y * 256 * PITCH, PITCH, PITCH)
    temp = dest.with_suffix(".tmp")
    with rasterio.open(
        temp,
        "w",
        driver="GTiff",
        width=SIZE * 256,
        height=SIZE * 256,
        count=3,
        dtype="uint8",
        crs="EPSG:3857",
        transform=transform,
        compress="deflate",
    ) as out:
        for path, (i, j) in zip(paths, offsets, strict=True):
            with MemoryFile(path.read_bytes()) as mem, mem.open() as src:
                rgb = src.read()
            if rgb.shape != (3, 256, 256) or np.ptp(rgb) == 0:
                raise ValueError(f"Missing coverage at {path}")
            out.write(rgb, window=rasterio.windows.Window(i * 256, j * 256, 256, 256))
        out.update_tags(year=year, source=f"IGN ORTHOIMAGERY.ORTHOPHOTOS{year}")
    temp.replace(dest)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, choices=[2021, 2024], default=2024)
    parser.add_argument("blocks", nargs="*", default=list(BLOCKS))
    args = parser.parse_args()
    for block in args.blocks:
        print(fetch(args.year, block))
