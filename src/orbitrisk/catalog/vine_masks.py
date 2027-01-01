"""Annual VRC interiors in the three fixed windows of each satellite pilot.

The two neighbours use the same RPG, 10 m erosion and 20 m support as the
central window. RPG editions have no confirmed publication timestamp.
Only the collector contacts the WFS. Model runs read cached files.
"""

import argparse
import gzip
import json
import os
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from typing import Any
from zipfile import ZipFile

import numpy as np
from rasterio.transform import Affine

from orbitrisk.catalog import (
    dated_collect,
    fields,
    parcel_masks,
    parcel_rpg,
    parcel_scenes,
    season_collect,
    season_metrics,
)
from orbitrisk.catalog.parcel_sites import SITES

Data = dict[str, Any]
ROOT = Path(
    os.getenv("ORBITRISK_VINE_MASKS_CACHE", Path.home() / "Library/Caches/OrbitRisk/vine-masks")
)
YEARS = tuple(range(2016, 2024))


@lru_cache(maxsize=1)
def _grids() -> dict[tuple[str, int], Data]:
    return season_collect.grids(fields=True)


def _window(code: str, year: int, pos: int) -> Data:
    if (
        code not in SITES
        or type(year) is not int
        or year not in YEARS
        or type(pos) is not int
        or pos not in (0, 1, 2)
    ):
        raise ValueError("Site ou millésime RPG inconnu.")
    return dated_collect.windows(code, _grids()[code, year + 2])[pos]


@lru_cache(maxsize=1)
def _centres() -> dict[str, tuple[season_metrics.Mask, int, Data]]:
    pilot = parcel_scenes.report("wine")
    scenes = {s["image_key"]: s for site in pilot["sites"] for s in site["scenes"]}
    result = {}
    with ZipFile(parcel_scenes.SNAPSHOT) as archive:
        sources = json.loads(fields._verified(archive, "sources.json", pilot["sources_sha256"]))[
            "scenes"
        ]
        for code in SITES:
            for year in YEARS:
                if year < 2018:
                    continue
                key = f"{code}-{year}"
                meta = sources[key]
                if any(meta[k] != v for k, v in _grids()[code, year + 2].items()):
                    raise ValueError("Grille centrale RPG décalée.")
                if key in scenes:
                    scene = scenes[key]
                    mask = season_metrics.mask(archive, scene, "wine")
                    count = len(scene["parcels"])
                else:
                    # Only sites without a single 10 m vine pixel are omitted from the report.
                    if archive.read("wine/" + key) != bytes(season_metrics.SIZE**2 // 8):
                        raise ValueError("Masque de vigne absent du rapport.")
                    mask = np.zeros((season_metrics.SIDE, season_metrics.SIDE), dtype=bool)
                    count = 0
                result[key] = mask, count, meta["rpg"]
    return result


def _collect(code: str, year: int, pos: int) -> None:
    grid = _window(code, year, pos)
    path = ROOT / f"{code}-{year}-{pos}.json.gz"
    if path.exists() or (pos == 0 and year >= 2018):
        return
    data = parcel_rpg.fetch(grid["lon"], grid["lat"], year, include_early=True)
    raw = json.dumps(dict(**data, grid=grid), allow_nan=False, sort_keys=True).encode()
    ROOT.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
        tmp.write(gzip.compress(raw, compresslevel=3, mtime=0))
    Path(tmp.name).replace(path)
    sleep(0.25)


def _interiors(parcels: list[Data], grid: Data) -> tuple[season_metrics.Mask, int]:
    if not any(p["crop"] == "wine" for p in parcels):
        return np.zeros((season_metrics.SIDE, season_metrics.SIDE), dtype=bool), 0
    # Keep other crops during erosion to discard any overlap exactly as at the centre.
    selected, labels = parcel_masks.interiors(parcels, grid["crs"], Affine(*grid["transform"]))
    ids = np.array([False] + [p["crop"] == "wine" for p in selected])
    count = int(ids[np.unique(labels)].sum())
    return np.asarray(season_metrics._blocks(ids[labels]).all(axis=(2, 3)), dtype=bool), count


def read(code: str, year: int, pos: int) -> tuple[season_metrics.Mask, int, Data]:
    """Return a 20 m mask, number of parcels with a 10 m interior pixel and WFS provenance."""
    grid = _window(code, year, pos)
    if pos == 0 and year >= 2018:
        mask, count, source = _centres()[f"{code}-{year}"]
        mask = mask.copy()
        source = source.copy()
    else:
        path = ROOT / f"{code}-{year}-{pos}.json.gz"
        data = json.loads(gzip.decompress(path.read_bytes()))
        source = data["source"]
        parcels = data["parcels"]
        if (
            data["grid"] != grid
            or len(parcels) != source["selected"]
            or len({p["id"] for p in parcels}) != len(parcels)
            or any(parcel_rpg.CODES[p["code"]][0] != p["crop"] for p in parcels)
        ):
            raise ValueError("Grille ou parcelles RPG incompatibles.")
        mask, count = _interiors(parcels, grid)
    if (
        source["year"] != year
        or source["crs"] != parcel_rpg.CRS
        or source["layer"] != f"RPG.{year}:parcelles_graphiques"
        or source["published"] is not None
        or source["url"] != source["requests"][0]["url"]
        or not source["url"].startswith(parcel_rpg.WFS + "?")
        or len(source["sha256"]) != 64
    ):
        raise ValueError("Source RPG incohérente.")
    return mask, count, source


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Lire tous les masques hors ligne.")
    verify = cli.parse_args().verify
    for year in YEARS:
        plots, pixels, sites = 0, 0, 0
        for code in SITES:
            for pos in range(3):
                if not verify:
                    _collect(code, year, pos)
                mask, count, _ = read(code, year, pos)
                plots += count
                pixels += int(mask.sum())
                sites += int(mask.sum() >= season_metrics.MIN_VALID)
        print(
            year, plots, "parcelles", pixels, "cellules", sites, "sites ≥ 25 cellules", flush=True
        )


if __name__ == "__main__":
    main()
