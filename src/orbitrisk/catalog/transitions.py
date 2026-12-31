"""Aggregate gross changes of class membership on the fixed 2 km Gironde grid."""

import json
from contextlib import ExitStack
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.features import geometry_mask
from rasterio.windows import Window

from orbitrisk.catalog.territories import BOUNDARY, manifest
from orbitrisk.detection.cover_change import CLASSES, VALID
from orbitrisk.detection.landcover import GRID, HEIGHT, ROOT, WIDTH, YEARS

CACHE = Path("data/processed/transitions.json")
SIDE = 200
MIN_PIXELS = SIDE**2 // 2


def aggregate(
    layers: dict[int, NDArray[np.uint8]], inside: NDArray[np.bool_], side: int
) -> tuple[NDArray[np.int64], dict[str, dict[str, list[int]]]]:
    """Count eligible pixels, then count flips for each pair on exactly that support."""
    height, width = inside.shape
    valid = np.isin(np.arange(256), VALID)
    common = inside.copy()
    for tile in layers.values():
        common &= valid[tile]

    def count(mask: NDArray[np.bool_]) -> NDArray[np.int64]:
        counts: NDArray[np.int64] = (
            mask.reshape(height // side, side, width // side, side)
            .sum(axis=(1, 3), dtype=np.int64)
            .ravel()
        )

        return counts

    areas = count(common)
    keep = areas >= side**2 / 2
    changes = {}
    for key, codes in CLASSES.items():
        lookup = np.isin(np.arange(256), codes)
        membership = {y: lookup[tile] & common for y, tile in layers.items()}
        changes[key] = {
            f"{a}-{b}": count(membership[a] ^ membership[b])[keep].tolist()
            for a, b in combinations(sorted(layers), 2)
        }
    return areas, changes


def build(geom: dict[str, Any], boundary: str) -> dict[str, Any]:
    assets = manifest()
    cells: list[int] = []
    areas: list[int] = []
    changes: dict[str, dict[str, list[int]]] = {k: {} for k in CLASSES}
    with ExitStack() as context:
        sources = {y: context.enter_context(rasterio.open(ROOT / f"{y}.tif")) for y in YEARS}
        for src in sources.values():
            if src.transform != GRID or src.crs != "EPSG:32630" or src.shape != (HEIGHT, WIDTH):
                raise ValueError("Misaligned classification")
        for top in range(0, HEIGHT, 5 * SIDE):
            window = Window(0, top, WIDTH, min(5 * SIDE, HEIGHT - top))
            inside = geometry_mask(
                [geom],
                out_shape=(int(window.height), WIDTH),
                transform=next(iter(sources.values())).window_transform(window),
                invert=True,
            )
            layers = {y: src.read(1, window=window) for y, src in sources.items()}
            counts, block = aggregate(layers, inside, SIDE)
            keep = np.flatnonzero(counts >= MIN_PIXELS)
            cells.extend((keep + (top // SIDE) * (WIDTH // SIDE)).tolist())
            areas.extend(counts[keep].tolist())
            for key, pairs in block.items():
                for pair, values in pairs.items():
                    changes[key].setdefault(pair, []).extend(values)
    if assets != manifest():
        raise ValueError("Land cover changed during build")
    return dict(
        boundary=boundary,
        assets=assets,
        cells=cells,
        areas=areas,
        changes=changes,
        x=GRID.c,
        y=GRID.f,
        size=SIDE * GRID.a,
        columns=WIDTH // SIDE,
    )


def main() -> None:
    import psycopg

    with psycopg.connect("") as db:
        row = db.execute(f"""SELECT ST_AsGeoJSON(ST_Collect(ST_Transform(geom,32630)),6)::json,
            d.sha256 FROM orbitrisk.observation JOIN orbitrisk.dataset d ON dataset_id=d.id
            WHERE dataset_id=({BOUNDARY}) GROUP BY d.sha256""").fetchone()
    if not row:
        raise ValueError("Missing municipal boundaries")
    data = build(*row)
    if not data["cells"]:
        raise ValueError("No comparable cells")
    temp = CACHE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, separators=(",", ":")))
    temp.replace(CACHE)
    print(CACHE, len(data["cells"]))


if __name__ == "__main__":
    main()
