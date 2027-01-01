"""Rebuild the four issue dates from pinned, local records without remote calls."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import (
    coverage,
    dated_assets,
    dated_build,
    dated_collect,
    fields,
    harvest,
    season,
    season_build,
    season_collect,
    season_metrics,
    season_weather,
    vine_collect,
    vine_masks,
    vine_overlap,
    wine_calendar,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.timeseries import coverage as network
from orbitrisk.timeseries import dated, forecast, phenology_models, vine_timing
from orbitrisk.timeseries import wine_calendar as calendar

Data = dict[str, Any]


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _shots(
    archive: ZipFile,
    sources: Data,
    code: str,
    year: int,
    pos: int,
    grid: Data,
    slots: dict[tuple[int, int], Data],
    mask: season_metrics.Mask,
) -> list[Data]:
    shots = []
    reference = vine_masks.read(code, 2018, 0)[0] if pos == 0 else None
    folder = dated_collect.folder(code, year, pos)
    for (m, half), item in sorted(slots.items()):
        proof = dated_assets.evidence(item, month=m)
        if not proof["available"] or sources["images"].setdefault(item["id"], proof) != proof:
            raise ValueError(f"{item['id']} · édition manquante ou incohérente.")
        meta, bands = season_build.read_bands(folder, grid | dict(year=year), m, half, item)
        observation, maps = season_metrics.measure_maps(mask, **bands)
        key = f"pixels/{code}-{year}-{pos}-{m}-{half}"
        raw = maps.tobytes()
        save(archive, key, raw)
        sources["bands"][key] = dict(
            calibration=meta["source"]["calibration"],
            sha256={k: _digest(v.tobytes()) for k, v in bands.items()},
        )
        shots.append(
            dict(
                **observation,
                fixed=season_metrics.measure(reference, **bands) if reference is not None else None,
                month=m,
                half=half,
                position=pos,
                key=key,
                sha256=_digest(raw),
                transform=[20, 0, grid["transform"][2], 0, -20, grid["transform"][5]],
                scene_id=item["id"],
                date=proof["date"],
                available=proof["available"],
            )
        )
    return shots


def observations(archive: ZipFile, sources: Data) -> dict[str, Data]:
    """Screen every window against the same lagged register, including unplanted sites."""
    grids = season_collect.grids(fields=True)
    records: dict[str, Data] = {}
    for code in sorted(SITES):
        for year in YEARS:
            grid = grids[code, year]
            mask_year = year - vine_timing.LAG
            windows = []
            slots = vine_collect.slots(code, year, grid)
            for pos, w in enumerate(dated_collect.windows(code, grid)):
                mask, parcels, source = vine_masks.read(code, mask_year, pos)
                pixels = int(mask.sum())
                key = f"masks/{code}-{mask_year}-{pos}"
                packed = np.packbits(mask).tobytes()
                save(archive, key, packed)
                sources["rpg"][key] = source
                shots = []
                if pixels >= season_metrics.MIN_VALID:
                    if (pos == 0 and code not in vine_collect.CENTRES) or (
                        pos and pos not in vine_collect.NEIGHBOURS.get(code, ())
                    ):
                        raise ValueError(f"Nouvelle zone viticole à collecter {key}.")
                    shots = _shots(archive, sources, code, year, pos, w, slots, mask)
                windows.append(
                    dict(
                        position=pos,
                        parcels=parcels,
                        pixels=pixels,
                        lon=w["lon"],
                        lat=w["lat"],
                        crs=w["crs"],
                        dx=w["dx"],
                        dy=w["dy"],
                        transform=[20, 0, w["transform"][2], 0, -20, w["transform"][5]],
                        mask_key=key,
                        mask_sha256=_digest(packed),
                        shots=shots,
                    )
                )
            records[f"{code}-{year}"] = dict(
                department=code, year=year, mask_year=mask_year, windows=windows
            )
    return records


def _sensitivity(folds: list[Data], sites: list[Data]) -> list[Data]:
    # Deliberately post-hoc. Eligibility at all dates can only be determined after August.
    matched = {
        (t["department"], t["year"], f["horizon"]): t["probabilities"]
        for f in folds
        for t in f["test"]
    }
    cases = []
    for site in sites:
        for r in site["seasons"]:
            series = [
                dict(
                    horizon=h, weather=dict(probabilities=matched.get((site["code"], r["year"], h)))
                )
                for h in calendar.HORIZONS
            ]
            cases.append(dict(actual=r["actual"], issues=series))
    return vine_timing.summary(cases, "weather")


def build(output: Path = wine_calendar.SNAPSHOT, *, verify: bool = False) -> None:
    import sklearn

    snapshot, digest = harvest.load()
    frame = coverage.report()
    sites = [{k: v for k, v in s.items() if k != "seasons"} for s in frame["sites"]]
    versions = dated_build.versions(snapshot)
    sources: Data = dict(
        coverage_sha256=frame["version"],
        harvest_sha256=digest,
        harvest=versions,
        rpg={},
        images={},
        bands={},
    )
    weather = season_weather.observations()
    rows, folds = calendar.replay(sites, weather, snapshot, versions)
    fixed = calendar.fixed_training(folds)
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            land = observations(archive, sources)
            result, vine_folds = vine_timing.compare(sites, land, rows, folds)
            matched, mask_folds = vine_timing.matched_masks(land, folds, rows)
            sources["fields_sha256"] = fields.report("wine")["version"]
            result.update(overlap=vine_overlap.overlap(), matched=matched)
            files = {
                "mask_folds.json": mask_folds,
                "weather.json": weather,
                "sources.json": sources,
                "observations.json": land,
                "weather_folds.json": folds,
                "satellite_folds.json": vine_folds,
                "fixed_folds.json": fixed,
            }
            hashes = {}
            for name, obj in files.items():
                body = forecast._json(obj)
                hashes[name] = _digest(body)
                save(archive, name, body)
            policy = dict(
                mask_lag=vine_timing.LAG,
                verified_rpg_version=False,
                minimum_train=dated.MIN_TRAIN,
                threshold=vine_timing.THRESHOLD,
                logistic_c=phenology_models.C,
                sklearn=sklearn.__version__,
                min_cells=season_metrics.MIN_VALID,
                min_clear=season_metrics.MIN_COVERAGE,
                observation_lag_months=2,
            )
            result.update(
                schema=1,
                crop="wine",
                years=network.YEARS,
                horizons=calendar.HORIZONS,
                legends=season.LEGENDS,
                policy=policy,
                files=hashes,
                fixed_training=_sensitivity(fixed, result["sites"]),
            )
            save(archive, "report.json", forecast._json(result))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec l’archive des échéances.")
        else:
            path.replace(output)
            wine_calendar.report.cache_clear()
    print({k: [s["all"]["n"] for s in scores] for k, scores in result["summary"].items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--verify", action="store_true", help="Recalculer sans remplacer les fichiers."
    )
    build(verify=cli.parse_args().verify)
