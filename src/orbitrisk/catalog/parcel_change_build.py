"""Reissue annual comparisons from the archived field labels and phase 26 grids."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray
from rasterio.transform import Affine

from orbitrisk.catalog import fields, harvest, parcel_change, parcel_masks, parcel_scenes
from orbitrisk.catalog.parcel_imagery import SIZE
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import YEARS
from orbitrisk.timeseries import forecast
from orbitrisk.timeseries import parcel_change as change

Data = dict[str, Any]
Footprints = dict[str, NDArray[np.intp]]


def _rasterize(path: Path, scene: Data, source: Data) -> Footprints:
    raw = json.loads(gzip.decompress(path.read_bytes()))
    if raw["year"] != YEARS[-1] or raw["source"] != source["rpg"]:
        raise ValueError("Origine des parcelles de référence incohérente.")
    features, grid = parcel_masks.interiors(
        raw["parcels"], scene["crs"], Affine(*scene["transform"])
    )
    return {f["id"]: np.flatnonzero(grid.ravel() == i) for i, f in enumerate(features, 1)}


def _reference(site: Data, crop: harvest.Crop, raw: Footprints | None) -> parcel_change.Labels:
    scene = site["scenes"][-1]
    if raw is not None:
        grid = np.zeros((SIZE, SIZE), dtype="<u2")
        for i, p in enumerate(scene["parcels"], 1):
            grid.ravel()[raw[p["id"]]] = i
        return grid
    old = next(
        s for s in parcel_change.report(crop)["sites"] if s["department"] == site["department"]
    )
    with ZipFile(parcel_change.SNAPSHOT) as z:
        return parcel_change.labels(z, old["mask_key"], old["mask_sha256"])


def _track(
    site: Data,
    crop: harvest.Crop,
    labels: parcel_change.Labels,
    ndvi: parcel_change.Grid,
    masks: parcel_change.Grid,
) -> Data:
    dates = [s["date"] for s in site["scenes"]]
    field_list = site["scenes"][-1]["parcels"]
    if (
        not np.array_equal(labels > 0, masks[-1] == change.CROPS.index(crop) + 1)
        or labels.max() != len(field_list)
        or len({p["id"] for p in field_list}) != len(field_list)
    ):
        raise ValueError("Empreintes de référence incompatibles avec les masques de 2025.")
    parcels = []
    for i, parcel in enumerate(field_list, 1):
        inside = labels == i
        if int(inside.sum()) != parcel["total"]:
            raise ValueError("Taille de parcelle de référence incohérente.")
        seasons = change.series(crop, dates, ndvi[:, inside], masks[:, inside])
        if seasons[-1]["pixels"] != parcel["pixels"]:
            raise ValueError("Nombre de pixels clairs différent de la référence.")
        parcels.append(
            {k: parcel[k] for k in ("id", "code", "path", "total")} | dict(field=i, seasons=seasons)
        )
    return {k: site[k] for k in ("department", "name", "lat", "lon")} | dict(parcels=parcels)


def generate(out: ZipFile, root: Path | None) -> None:
    crops = get_args(harvest.Crop)
    inputs = {c: parcel_scenes.report(c)["version"] for c in crops}
    reports: dict[harvest.Crop, list[Data]] = {c: [] for c in crops}
    digest = parcel_scenes.report("wine")["sources_sha256"]
    with ZipFile(parcel_scenes.SNAPSHOT) as src:
        provenance = json.loads(fields._verified(src, "sources.json", digest))
        for code, sites in parcel_change.sources().items():
            scenes, ndvi, masks = parcel_change.stack(src, sites)
            raw = None
            if root is not None:
                key = scenes[-1]["image_key"]
                raw = _rasterize(root / key / "rpg.json.gz", scenes[-1], provenance["scenes"][key])
            for crop, site in sites.items():
                if not site["scenes"][-1]["parcels"]:
                    continue
                labels = _reference(site, crop, raw)
                data = _track(site, crop, labels, ndvi, masks)
                packet = labels.tobytes()
                name = f"labels/{crop}/{code}"
                save(out, name, packet)
                data.update(mask_key=name, mask_sha256=hashlib.sha256(packet).hexdigest())
                reports[crop].append(data)
    for crop, group in reports.items():
        rows = [r for s in group for p in s["parcels"] for r in p["seasons"]]
        summary = change.stats(rows)
        report = dict(
            schema=1,
            crop=crop,
            label=harvest.LABELS[crop],
            sites=group,
            years=YEARS,
            inputs=inputs,
            sources_sha256=digest,
            policy=change.POLICY,
            legend=parcel_scenes.LEGEND,
            summary=summary,
            annual={str(y): change.stats([r for r in rows if r["year"] == y]) for y in YEARS},
        )
        save(out, crop + ".json", forecast._json(report))
        print(crop, len(group), summary, flush=True)


def build(root: Path | None = None, *, verify: bool = False) -> None:
    output = parcel_change.SNAPSHOT
    with TemporaryDirectory(dir=output.parent) as temp:
        path = Path(temp) / output.name
        with ZipFile(path, "w") as archive:
            generate(archive, root)
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    new.read(k) != old.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec les trajectoires archivées.")
        else:
            path.replace(output)
            parcel_change.report.cache_clear()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rpg", type=Path, help="Reconstruire les emprises depuis le cache RPG 2025.")
    cli.add_argument("--verify", action="store_true", help="Recalculer sans remplacer le fichier.")
    args = cli.parse_args()
    build(args.rpg, verify=args.verify)
