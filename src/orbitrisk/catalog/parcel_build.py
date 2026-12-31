"""Build the portable crop-window archive from cached, dated RPG and Sentinel-2 inputs."""

import gzip
import hashlib
import json
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, get_args
from zipfile import ZipFile

import numpy as np
from pyproj import Transformer
from rasterio.transform import Affine

from orbitrisk.catalog import harvest, parcel_collect, parcel_masks
from orbitrisk.catalog.parcel_imagery import SIZE
from orbitrisk.catalog.parcel_scenes import LEGEND, SNAPSHOT, save
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.timeseries import forecast, parcel_backtest, training

Data = dict[str, Any]
NOTES = {
    "wheat": "Blé tendre d’hiver et de printemps (BTH, BTP). Rendement départemental.",
    "wine": "Vigne (VRC). La destination vinicole ne peut pas toujours être vérifiée.",
    "maize": "Maïs (MIS), grain et ensilage confondus. Rendement du grain non comparable.",
    "potato": "Pomme de terre (PTC). Les usages peuvent différer de la série de consommation.",
    "carrot": "Carotte (CAR). Peu de sites pilotes couvrent cette culture.",
}


def load(folder: Path, code: str, year: int) -> tuple[Data, Data]:
    with np.load(folder / "image.npz", allow_pickle=False) as arrays:
        image = json.loads(str(arrays["metadata"].item()))
        for key in ("red", "nir", "scl"):
            image[key] = arrays[key]
            if arrays[key].shape != (SIZE, SIZE):
                raise ValueError("Grille Sentinel-2 de taille inattendue.")
    rpg = json.loads(gzip.decompress((folder / "rpg.json.gz").read_bytes()))
    _, lon, lat = SITES[code]
    day = date.fromisoformat(image["date"])
    grid = Affine(*image["transform"])
    x, y = Transformer.from_crs(4326, image["crs"], always_xy=True).transform(lon, lat)
    if (
        image["centre"] != [lon, lat]
        or rpg["centre"] != [lon, lat]
        or image["year"] != year
        or rpg["year"] != year
        or rpg["source"]["year"] != year
        or (day.year, day.month) != (year, 5)
        or rpg["source"]["crs"] != "EPSG:2154"
        or grid != Affine(10, 0, round(x / 20) * 20 - 1280, 0, -10, round(y / 20) * 20 + 1280)
    ):
        raise ValueError("Année, projection ou emplacement incohérent.")
    return image, rpg


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _scene(z: ZipFile, folder: Path, code: str, year: int) -> tuple[Data, Data]:
    image, rpg = load(folder, code, year)
    ndvi = parcel_collect.index(image)
    # This compact grid is for preview and GIS export only. Compute statistics first.
    preview = np.where(np.isfinite(ndvi), np.rint((ndvi + 1) * 100), 255).astype(np.uint8).tobytes()
    key = f"{code}-{year}"
    save(z, "ndvi/" + key, preview)
    fields, labels = parcel_masks.interiors(
        rpg["parcels"], image["crs"], Affine(*image["transform"])
    )
    scenes = {}
    for crop in harvest.LABELS:
        metrics, packed = parcel_masks.measure(ndvi, labels, fields, crop)
        save(z, crop + "/" + key, packed)
        scenes[crop] = dict(
            year=year,
            date=image["date"],
            scene_id=image["id"],
            source_url=image["source"]["url"],
            rpg_url=rpg["source"]["url"],
            image_key=key,
            crs=image["crs"],
            transform=image["transform"],
            image_sha256=_digest(preview),
            mask_sha256=_digest(packed),
            **metrics,
        )
    provenance = dict(
        rpg=rpg["source"],
        sentinel=image["source"],
        scene_id=image["id"],
        crs=image["crs"],
        transform=image["transform"],
        bands={k: _digest(image[k].tobytes()) for k in ("red", "nir", "scl")},
    )
    return scenes, provenance


def build(root: Path = parcel_collect.ROOT, output: Path = SNAPSHOT) -> None:
    sites: dict[harvest.Crop, list[Data]] = {c: [] for c in get_args(harvest.Crop)}
    sources = training.build(training.Options(features="satellite"))["sources"]
    sources.update(
        attribution="Contains modified Copernicus Sentinel data (2018–2025), IGN / ASP RPG.",
        commune="https://geo.api.gouv.fr/communes",
        scenes={},
    )
    for crop in sites:
        sources["harvest"].update(training.build(training.Options(crop=crop))["sources"]["harvest"])
    with NamedTemporaryFile(dir=output.parent) as tmp:
        with ZipFile(tmp, "w") as archive:
            for code, (name, lon, lat) in SITES.items():
                observations = []
                for year in YEARS:
                    key = f"{code}-{year}"
                    scenes, meta = _scene(archive, root / key, code, year)
                    observations.append(scenes)
                    sources["scenes"][key] = meta
                for crop in sites:
                    series = [s[crop] for s in observations]
                    if any(s["total"] for s in series):
                        sites[crop].append(
                            dict(department=code, name=name, lon=lon, lat=lat, scenes=series)
                        )
            content = forecast._json(sources)
            save(archive, "sources.json", content)
            crops = [c for c in sites if sites[c]]
            for crop in crops:
                group = sites[crop]
                test = parcel_backtest.run(crop, group)
                body = dict(
                    schema=1,
                    crop=crop,
                    crop_label=harvest.LABELS[crop],
                    crops=crops,
                    years=YEARS,
                    note=NOTES[crop],
                    sites=group,
                    legend=LEGEND,
                    backtest=test,
                    sources_sha256=_digest(content),
                    policy=dict(
                        month=5,
                        window_m=SIZE * 10,
                        pixel_m=10,
                        scl=[4, 5, 6],
                        min_pixels=parcel_masks.MIN_PIXELS,
                        min_clear=parcel_masks.MIN_CLEAR,
                        border_m=parcel_masks.BORDER,
                        mask_year="same_campaign",
                        verified_historical_availability=False,
                        attribution=sources["attribution"],
                    ),
                )
                save(archive, crop + ".json", forecast._json(body))
                entries = [s for t in group for s in t["scenes"]]
                print(
                    crop,
                    len(group),
                    "sites",
                    sum(s["eligible"] for s in entries),
                    "valid",
                    sum(len(s["parcels"]) for s in entries),
                    "parcels",
                    test["n"] if test else 0,
                    "tests",
                    flush=True,
                )
        tmp.flush()
        # Replace the previous complete snapshot only after the final model succeeded.
        with NamedTemporaryFile(dir=output.parent, delete=False) as final:
            tmp.seek(0)
            final.write(tmp.read())
        Path(final.name).replace(output)


if __name__ == "__main__":
    build()
