"""Rebuild annual parcel IDs on the common 20 m Sentinel-2 vineyard grid.

Only the build step reads local RPG geometry caches. Encoded IDs are local to
one window and one declaration year. Zero means no unambiguous parcel.
"""

import argparse
import gzip
import hashlib
import json
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray
from rasterio.transform import Affine

from orbitrisk.catalog import (
    fields,
    parcel_collect,
    parcel_masks,
    parcel_rpg,
    season_metrics,
    vine_masks,
    wine_calendar,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.timeseries import forecast

SNAPSHOT = Path(__file__).with_name("frost_parcels.zip")
Data = dict[str, Any]
Labels = NDArray[np.uint16]
SHAPE = (season_metrics.SIDE, season_metrics.SIDE)


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _key(code: str, year: int, window: Data, mask: season_metrics.Mask) -> str:
    pos = window["position"]
    if type(year) is not int or year not in YEARS:
        raise ValueError("Campagne des parcelles incompatible.")
    key = f"masks/{code}-{year - 2}-{pos}"
    if (
        code not in SITES
        or type(pos) is not int
        or pos not in (0, 1, 2)
        or window["mask_key"] != key
        or mask.shape != SHAPE
        or mask.dtype != np.bool_
        or int(mask.sum()) != window["pixels"]
        or _digest(np.packbits(mask).tobytes()) != window["mask_sha256"]
    ):
        raise ValueError("Masque de vigne ou millésime RPG incompatible.")
    return key


@cache
def _sources() -> Data:
    name = "sources.json"
    with ZipFile(wine_calendar.SNAPSHOT) as archive:
        raw = fields._verified(archive, name, wine_calendar.report()["files"][name])
    result: Data = json.loads(raw)["rpg"]
    return result


def _parcels(code: str, vintage: int, pos: int, grid: Data, key: str) -> list[Data]:
    central = pos == 0 and vintage >= 2018
    path = (
        parcel_collect.ROOT / f"{code}-{vintage}" / "rpg.json.gz"
        if central
        else vine_masks.ROOT / f"{code}-{vintage}-{pos}.json.gz"
    )
    data = json.loads(gzip.decompress(path.read_bytes()))
    source = data["source"]
    parcels: list[Data] = data["parcels"]
    if (
        source != _sources()[key]
        or source["year"] != vintage
        or source["crs"] != parcel_rpg.CRS
        or (central and (data["year"] != vintage or data["centre"] != list(SITES[code][1:])))
        or (not central and data["grid"] != grid)
        or len(parcels) != source["selected"]
        or len({p["id"] for p in parcels}) != len(parcels)
        or any(
            not isinstance(p["id"], str)
            or not p["id"]
            or parcel_rpg.CODES[p["code"]][0] != p["crop"]
            for p in parcels
        )
    ):
        raise ValueError("Déclarations RPG incompatibles avec la fenêtre d’origine.")
    return parcels


def labels(
    code: str, year: int, window: Data, mask: season_metrics.Mask
) -> tuple[Labels, list[str]]:
    """Cross-check the exact binary support, then keep four centres of the same parcel."""
    key = _key(code, year, window, mask)
    pos = window["position"]
    grid = vine_masks._window(code, year - 2, pos)
    if window["crs"] != grid["crs"] or window["transform"] != [
        20,
        0,
        grid["transform"][2],
        0,
        -20,
        grid["transform"][5],
    ]:
        raise ValueError("Grille des parcelles décalée.")
    parcels = _parcels(code, year - 2, pos, grid, key)
    # Keep other crops during erosion and overlap rejection, just as in phase 38.
    selected, raster = parcel_masks.interiors(parcels, grid["crs"], Affine(*grid["transform"]))
    vines = np.array([False] + [p["crop"] == "wine" for p in selected])
    blocks = season_metrics._blocks(raster)
    if (
        not np.array_equal(vines[blocks].all(axis=(2, 3)), mask)
        or int(vines[np.unique(raster)].sum()) != window["parcels"]
    ):
        raise ValueError("Les déclarations ne reproduisent pas le masque de vigne.")
    first = blocks[:, :, 0, 0]
    valid = mask & (blocks == first[:, :, None, None]).all(axis=(2, 3))
    used, inverse = np.unique(first[valid], return_inverse=True)
    pixels = np.zeros(SHAPE, dtype=np.uint16)
    pixels[valid] = inverse + 1
    return pixels, [""] + [selected[i - 1]["id"] for i in used]


def read(
    z: ZipFile, code: str, year: int, window: Data, mask: season_metrics.Mask
) -> tuple[Labels, list[str]]:
    """Read one portable 20 m grid without consulting the local raw caches."""
    key = _key(code, year, window, mask)
    manifest = json.loads(z.read("manifest.json"))
    if manifest["calendar_sha256"] != wine_calendar.report()["version"] or manifest["schema"] != 1:
        raise ValueError("Édition des grilles parcellaires incompatible.")
    meta = manifest["windows"][key]
    if any(meta[k] != window[k] for k in ("mask_sha256", "crs", "transform")):
        raise ValueError("Grille ou masque de vigne incompatible.")
    ids = json.loads(fields._verified(z, key + ".json", meta["ids_sha256"]))
    raw = fields._verified(z, key + ".u16", meta["labels_sha256"])
    grid = np.frombuffer(raw, dtype="<u2").reshape(SHAPE)
    if (
        not isinstance(ids, list)
        or not ids
        or ids[0] != ""
        or any(not isinstance(i, str) or not i for i in ids[1:])
        or len(set(ids)) != len(ids)
        or meta["parcels"] != len(ids) - 1
        or meta["pixels"] != int(np.count_nonzero(grid))
        or meta["parcels"] > window["parcels"]
        or np.any(grid[~mask])
        or not np.array_equal(np.unique(grid[grid > 0]), np.arange(1, len(ids)))
    ):
        raise ValueError("Identifiants ou cellules parcellaires incompatibles.")
    return grid, ids


def build(output: Path = SNAPSHOT, *, verify: bool = False) -> None:
    calendar = wine_calendar.report()
    windows: Data = {}
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(wine_calendar.SNAPSHOT) as source, ZipFile(path, "w") as archive:
            name = "observations.json"
            records = json.loads(fields._verified(source, name, calendar["files"][name]))
            for r in records.values():
                for w in r["windows"]:
                    if not w["shots"]:
                        continue
                    key = w["mask_key"]
                    packed = fields._verified(source, key, w["mask_sha256"])
                    mask = (
                        np.unpackbits(np.frombuffer(packed, dtype=np.uint8))
                        .reshape(SHAPE)
                        .astype(bool)
                    )
                    grid, ids = labels(r["department"], r["year"], w, mask)
                    raw = grid.astype("<u2", copy=False).tobytes()
                    names = forecast._json(ids)
                    save(archive, key + ".u16", raw)
                    save(archive, key + ".json", names)
                    windows[key] = dict(
                        mask_sha256=w["mask_sha256"],
                        crs=w["crs"],
                        transform=w["transform"],
                        labels_sha256=_digest(raw),
                        ids_sha256=_digest(names),
                        pixels=int((grid > 0).sum()),
                        parcels=len(ids) - 1,
                    )
            save(
                archive,
                "manifest.json",
                forecast._json(
                    dict(schema=1, calendar_sha256=calendar["version"], windows=windows)
                ),
            )
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    new.read(k) != old.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive des grilles parcellaires.")
        else:
            path.replace(output)
    print(
        len(windows), "fenêtres", sum(w["pixels"] for w in windows.values()), "cellules attribuées"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
