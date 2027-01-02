"""Reproduce the pre-registered V2 replay without changing the engine or the archives."""

import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import xarray as xr

from orbitrisk.batch.manifest import load_aoi_batch_manifest
from orbitrisk.batch.requests import risk_request_payload_from_manifest_entry
from orbitrisk.engine import prepare_raster_job
from orbitrisk.geo.aoi import prepare_aoi
from orbitrisk.masking.vector_mask import crop_mask_from_geojson
from orbitrisk.processing.datacube import summarize_datacube
from orbitrisk.risk_engine import RiskEngine
from orbitrisk.schemas.request import SeasonalRequest
from orbitrisk.timeseries.compositing import expected_periods
from orbitrisk.timeseries.seasonal import seasonal_result

MANIFEST = Path("examples/rpg_2023_vineyard_candidate_manifest.json")
YEARS = (2021, 2022, 2023)
BANDS = ("B08", "B11", "SCL")


def design(manifest, entry, year, without_2022=False):
    if without_2022 and year != 2023:
        raise ValueError("The sensitivity check is only defined for 2023")
    reference = (2019, 2020, 2021) if without_2022 else tuple(range(year - 3, year))
    anchor = date(year - 3, 6, 1)
    if without_2022:
        # Extend rather than shift the original ten-day grid. Supply no 2022 scenes.
        anchor -= timedelta(days=370)
    payload = risk_request_payload_from_manifest_entry(
        manifest,
        entry,
        base_dir=MANIFEST.parent,
        date_start=anchor,
        date_end=date(year, 8, 31),
    )
    payload.update(indices=["ndmi"], target={"start": f"{year}-07-01", "end": f"{year}-08-31"})
    payload["time_series"]["baseline"]["years"] = year - reference[0]
    return SeasonalRequest.model_validate(payload), reference


def weather_for(weather, parcel, year):
    match = weather["matches"][parcel]
    if match is None:
        return dict(station=None, km=None, normals=None, rain_mm=None, p20_mm=None, dry=None)
    rain = weather["stations"][match["station"]]["mm"]
    history = [rain[str(y)] for y in range(1991, 2021) if str(y) in rain]
    if len(history) < 25 or any(str(y) not in rain for y in YEARS):
        raise ValueError("Incomplete station retained")
    # Daily readings have one decimal place so P20 needs at most two.
    p20 = round(float(np.quantile(history, 0.2, method="linear")), 2)
    mm = rain[str(year)]
    return dict(**match, normals=len(history), rain_mm=mm, p20_mm=p20, dry=mm <= p20)


class Cubes:
    """Supply only the four specified, equally sampled summers to the V2 engine."""

    def __init__(self, path, parcel, years):
        self.data = {}
        self.sources = []
        for year in years:
            key = f"{parcel}-{year}"
            source = path / f"{key}.npz"
            log = path / f"{key}.errors"
            errors = log.read_text().splitlines() if log.exists() else []
            ids = []
            if not source.exists():
                status = "collection_failed"
            else:
                with np.load(source, allow_pickle=False) as archive:
                    ids = archive["ids"].tolist()
                    status = "ok" if ids else "no_scenes"
                    if ids:
                        dates = archive["time"]
                        if not all(
                            f"{year}-06-01" <= str(t)[:10] <= f"{year}-08-31" for t in dates
                        ):
                            raise ValueError("Scene outside selected summer")
                        self.data[year] = xr.Dataset(
                            {k: (("time", "y", "x"), archive[k]) for k in BANDS},
                            coords={"time": dates},
                        )
            self.sources.append(
                dict(
                    parcel=parcel,
                    year=year,
                    status=status,
                    attempt_errors="|".join(errors),
                    items="|".join(ids),
                )
            )

    def load_datacube(self, query, *, geobox):
        cube = xr.concat(list(self.data.values()), dim="time")
        if (cube.sizes["y"], cube.sizes["x"]) != tuple(geobox.shape):
            raise ValueError("Unexpected crop window")
        return cube


def scene_metrics(request, cubes):
    """Freeze the daily means before V2 selects composites, including rejected scenes."""
    mask = request.masking
    aoi = prepare_aoi(
        request.aoi.model_dump(), source_crs=request.crs, negative_buffer_m=mask.negative_buffer_m
    )
    job = prepare_raster_job(
        aoi,
        date_start=request.date_range.start,
        date_end=request.date_range.end,
        resolution_m=request.resolution_m,
    )
    crop = crop_mask_from_geojson(
        request.crop_mask.model_dump(),
        source_crs=request.crop_mask_crs,
        grid=job.grid,
        clip_geometry=aoi.analysis_geometry,
    )
    for year, cube in cubes.data.items():
        daily = summarize_datacube(
            cube,
            aoi_mask=job.aoi_mask,
            crop_mask=crop.mask,
            requested_indices=["ndmi"],
            min_valid_pixels=mask.min_valid_pixels,
            min_clear_fraction=mask.min_clear_fraction,
            exclude_scl_classes=set(mask.exclude_scl_classes),
        )
        for obs in daily:
            stats = obs.stats
            yield dict(
                parcel=request.request_id,
                year=year,
                observed=obs.observed_at,
                ndmi=stats.index_stats.get("ndmi", {}).get("mean"),
                quality=stats.quality,
                valid_pixels=stats.valid_pixel_count,
                cloud_pct=stats.cloud_pct,
                flags="|".join(stats.quality_flags),
            )


def case(request, reference, cubes, supported_years):
    year = request.target.start.year
    parcel = request.request_id
    key = dict(parcel=parcel, summer=year, reference="|".join(map(str, reference)))
    periods = [
        f"{a}/{b}"
        for a, b in expected_periods(
            start=request.target.start,
            end=request.target.end,
            anchor=request.date_range.start,
            temporal=request.aggregation.temporal,
        )
    ]
    problems = [f"{s['year']}:{s['status']}" for s in cubes.sources if s["status"] != "ok"]
    incomplete = set(reference) - supported_years
    summary = dict(
        **key,
        collection="|".join(problems) or "ok",
        reference_complete=not incomplete,
        status=None,
        trigger=None,
        episode_min=None,
        low=None,
        expected=len(periods),
        usable=None,
        missing=None,
        unusable=None,
        poor=None,
        moderate=None,
        episodes=None,
    )
    if any(s["status"] == "collection_failed" for s in cubes.sources):
        summary["status"] = "collection_failed"
        return summary, []
    if year not in cubes.data:
        summary["status"] = "no_scenes"
        return summary, []
    engine = RiskEngine(cubes, provider_name="planetary-computer", collection="sentinel-2-l2a")
    quote = engine.quote(request, max_items=40)
    result = seasonal_result(request, quote)
    by_period = {o.period: o for o in quote.series}
    rows = []
    for period in periods:
        obs = by_period.get(period)
        stats = obs.indices.get("ndmi") if obs else None
        rows.append(
            dict(
                **key,
                period=period,
                observed=obs.date if obs else None,
                quality=obs.quality if obs else "missing",
                flags="|".join(obs.quality_flags) if obs else None,
                valid_pixels=obs.valid_pixel_count if obs else None,
                cloud_pct=obs.cloud_pct if obs else None,
                ndmi=stats.mean if stats else None,
                ema=stats.ema if stats else None,
                baseline_n=stats.baseline_count if stats else None,
                percentile=stats.baseline_percentile if stats and not incomplete else None,
                in_episode=bool(
                    obs and any(e.period.start <= obs.date <= e.period.end for e in result.episodes)
                ),
            )
        )
    usable = [r["ema"] is not None for r in rows]
    has_pair = any(a and b for a, b in zip(usable, usable[1:], strict=False))
    ranks = [e.minimum_percentile for e in result.episodes if e.minimum_percentile is not None]
    summary.update(
        status=quote.status if has_pair else "insufficient",
        trigger=quote.risk_signal.trigger_candidate if has_pair else None,
        usable=sum(usable),
        missing=len(result.missing_periods),
        unusable=len(result.unusable_periods),
        poor=sum(r["quality"] == "poor" for r in rows),
        moderate=sum(r["quality"] == "moderate" for r in rows),
        episodes="|".join(f"{e.period.start}/{e.period.end}" for e in result.episodes),
    )
    if ranks and not incomplete:
        summary.update(
            episode_min=min(ranks), low=any(e.low_percentile is True for e in result.episodes)
        )
    return summary, rows


def save(path, rows):
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(folder, weather, output):
    manifest = load_aoi_batch_manifest(MANIFEST)
    cases, sensitivity, periods, sources = [], [], [], {}
    observations = []
    for entry in manifest.aois:
        base, _ = design(manifest, entry, 2023)
        all_summers = Cubes(folder, entry.aoi_id, range(2018, 2024))
        daily = list(scene_metrics(base, all_summers))
        observations.extend(daily)
        supported = {
            r["year"] for r in daily if r["ndmi"] is not None and r["quality"] != "rejected"
        }
        for record in all_summers.sources:
            sources[record["parcel"], record["year"]] = record
        for year, alt in [(y, False) for y in YEARS] + [(2023, True)]:
            request, reference = design(manifest, entry, year, alt)
            cubes = Cubes(folder, entry.aoi_id, (*reference, year))
            row, series = case(request, reference, cubes, supported)
            row.update(weather_for(weather, entry.aoi_id, year))
            (sensitivity if alt else cases).append(row)
            periods.extend(series)
    output.mkdir(parents=True, exist_ok=True)
    save(output / "cases.csv", cases)
    save(output / "sensitivity.csv", sensitivity)
    save(output / "scenes.csv", list(sources.values()))
    if observations:
        save(output / "observations.csv", observations)
    if periods:
        save(output / "periods.csv", periods)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("weather", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.folder, json.loads(args.weather.read_bytes()), args.output)
