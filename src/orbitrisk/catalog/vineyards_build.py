"""Recompute paired 2018 vineyard and whole-square statistics from raw Sentinel-2 bands."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import (
    coverage,
    dated_assets,
    fields,
    harvest,
    season,
    season_build,
    season_collect,
    season_metrics,
    spring,
    vineyards,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import YEARS
from orbitrisk.timeseries import coverage as network
from orbitrisk.timeseries import dated, forecast, local_climate, phenology_models
from orbitrisk.timeseries import vineyards as models

Data = dict[str, Any]


def inputs() -> tuple[Data, Data, list[Data], dict[str, Data]]:
    """Load station observations and annual crop layers without carrying earlier forecasts."""
    frame = coverage.report()
    pilot = fields.report("wine")
    with ZipFile(coverage.SNAPSHOT) as z:

        def read(name: str) -> Data:
            return dict(json.loads(fields._verified(z, name, frame["files"][name])))

        weather = read("weather.json")
        provenance = read("sources.json")
    with ZipFile(spring.SNAPSHOT) as z:
        earlier = spring.report("wine")
        stamps = json.loads(fields._verified(z, "sources.json", earlier["files"]["sources.json"]))
        if (
            provenance["spring_sha256"] != earlier["version"]
            or stamps["fields"]["wine"] != pilot["version"]
        ):
            raise ValueError("Versions de printemps incompatibles.")
    provenance.update(
        coverage_sha256=frame["version"],
        fields_sha256=pilot["version"],
        rpg={},
        images={},
        mask_year=2018,
        verified_rpg_version=False,
    )
    grids = season_collect.grids(fields=True)
    records: dict[str, Data] = {}
    with ZipFile(fields.SNAPSHOT) as z:
        sources = json.loads(
            fields._verified(z, "wine/sources.json", pilot["files"]["sources.json"])
        )
        for site in pilot["sites"]:
            code = site["code"]
            first = site["seasons"][0]
            if first["year"] != 2018 or [r["year"] for r in site["seasons"]] != list(YEARS):
                raise ValueError("Historique des masques incomplet.")
            mask = fields._mask(z, first).astype(bool)
            if not mask.any():
                continue
            for campaign in site["seasons"]:
                year = campaign["year"]
                grid = grids[code, year]
                if (
                    grid != grids[code, 2018]
                    or first["crs"] != grid["crs"]
                    or first["transform"]
                    != [20, 0, grid["transform"][2], 0, -20, grid["transform"][5]]
                    or campaign["transform"] != first["transform"]
                    or campaign["crs"] != first["crs"]
                ):
                    raise ValueError("Grilles de vigne incompatibles.")
                key = f"{code}-{year}"
                folder = season_collect.ROOT / key
                items = json.loads((folder / "index.json").read_bytes())
                slots = season_collect.select(items, year, grid)
                if not slots or len(slots) != len(items):
                    raise ValueError("Catalogue incomplet ou ambigu.")
                months = []
                for m in campaign["months"]:
                    month = m["month"]
                    if month not in (3, 4, 5):
                        continue
                    shots = []
                    for shot in m["shots"]:
                        half = shot["half"]
                        item = slots.get((month, half))
                        if (item and item["id"]) != shot["scene_id"]:
                            raise ValueError("Scène différente du catalogue.")
                        record = {
                            k: shot[k]
                            for k in ("date", "half", "scene_id", "key", "sha256", "url", "zone")
                        }
                        record.update(available=None, vineyard=None)
                        if item:
                            proof = dated_assets.evidence(item, month=month)
                            if proof != stamps["images"][item["id"]] or not proof["available"]:
                                raise ValueError("Édition Sentinel-2 incompatible.")
                            original = sources["images"][shot["key"]]
                            _, bands = season_build.read_bands(
                                folder, grid | dict(year=year), month, half, item
                            )
                            if (
                                original["date"] != shot["date"]
                                or original["id"] != item["id"]
                                or proof["date"] != shot["date"]
                                or proof["url"] != shot["url"]
                                or original["bands_sha256"]
                                != {
                                    k: hashlib.sha256(v.tobytes()).hexdigest()
                                    for k, v in bands.items()
                                }
                            ):
                                raise ValueError(
                                    "Bandes satellite différentes de l’édition de référence."
                                )
                            zone, pixels = season_metrics.measure_maps(np.ones_like(mask), **bands)
                            if zone != shot["zone"] or not np.array_equal(
                                pixels, fields._grid(z, shot)
                            ):
                                raise ValueError("Mesures du carré incompatibles.")
                            vineyard = season_metrics.measure(mask, **bands)
                            if year == 2018 and vineyard != shot["crop"]:
                                raise ValueError("Mesure du masque initial incohérente.")
                            record.update(available=proof["available"], vineyard=vineyard)
                            provenance["images"][shot["key"]] = dict(version=proof, bands=original)
                        shots.append(record)
                    months.append(dict(month=month, shots=shots))

                # No annual mask contributes to any predictor or chooses a scene.
                current = fields._mask(z, campaign).astype(bool)
                provenance["rpg"][key] = sources["rpg"][key]
                records[key] = dict(
                    department=code,
                    year=year,
                    months=months,
                    mask_key=first["mask_key"],
                    mask_sha256=first["mask_sha256"],
                    crs=first["crs"],
                    transform=first["transform"],
                    pixels=first["pixels"],
                    current_mask_key=campaign["mask_key"],
                    current_sha256=campaign["mask_sha256"],
                    current_pixels=int(current.sum()),
                    intersection_pixels=int((mask & current).sum()),
                )
    sites = [
        {k: v for k, v in s.items() if k != "seasons"}
        | dict(vineyard=f"{s['code']}-2018" in records)
        for s in frame["sites"]
    ]
    return weather, provenance, sites, records


def build(output: Path = vineyards.SNAPSHOT, *, verify: bool = False) -> None:
    import sklearn

    weather, sources, sites, land = inputs()
    snapshot, digest = harvest.load()
    if digest != sources["harvest_sha256"]:
        raise ValueError("Édition des rendements modifiée.")
    rows, climate_folds = local_climate.replay(sites, weather, snapshot, sources["harvest"])
    result, image_folds = models.compare(sites, land, rows, climate_folds)
    files = {
        "observations.json": land,
        "sources.json": sources,
        "weather_folds.json": climate_folds,
        "vineyard_folds.json": image_folds,
    }
    hashes = {"weather.json": coverage.report()["files"]["weather.json"]}
    rules = dict(
        mask_year=2018,
        verified_rpg_version=False,
        models=models.PANELS,
        window=local_climate.WINDOW,
        min_history=local_climate.MIN_HISTORY,
        lag=2,
        min_train=dated.MIN_TRAIN,
        threshold=0.5,
        logistic_c=phenology_models.C,
        min_clear=season_metrics.MIN_COVERAGE,
        min_cells=season_metrics.MIN_VALID,
        sklearn=sklearn.__version__,
    )
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            for name, obj in files.items():
                body = forecast._json(obj)
                hashes[name] = hashlib.sha256(body).hexdigest()
                save(archive, name, body)
            result.update(
                schema=1,
                crop="wine",
                years=network.YEARS,
                policy=rules,
                legends=season.LEGENDS,
                files=hashes,
            )
            save(archive, "report.json", forecast._json(result))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive des vignes.")
        else:
            path.replace(output)
            vineyards.report.cache_clear()
    print({k: v["n"] for k, v in result["summary"].items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--verify", action="store_true", help="Recalculer sans remplacer les fichiers."
    )
    build(verify=cli.parse_args().verify)
