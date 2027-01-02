"""Reproduce the weather histories for national transfers on the half-degree CRU grid."""

import argparse
import calendar
import gzip
import hashlib
import json
import subprocess
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray

from orbitrisk.catalog import earth_grid, earth_grid_build, earth_reference_build, land_build
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
Values = NDArray[np.float64]
Mask = NDArray[np.bool_]
Array = NDArray[Any]
FIRST = 1981
YEARS = range(1992, 2026)
LOOKBACK = 10
MIN_CELLS = 3
MIN_COVERAGE = 40
SNAPSHOT = Path(__file__).with_name("global_weather.json.gz")


def monthly(cru: Path, pet: Path) -> Data:
    """Load verified raw files. Mask unsupported observations rather than filling them."""
    checks = {r["url"]: r["sha256"] for r in earth_grid.load()["meta"]["files"]}
    extra = json.loads(land_build.SOURCES.read_bytes())
    arrays: Data = {}
    mask = None
    for start, end in earth_grid.PERIODS:
        count = (end - start + 1) * 12
        pos = (start - FIRST) * 12
        for var in ("pre", "tmp"):
            for kind in ("dat", "stn"):
                url = earth_grid.source_url(var, kind, start, end)
                raw, _ = earth_grid_build.acquire(cru, url, False, checks[url])
                land, values = earth_grid_build.decode(raw, count, kind, var)
                if mask is None:
                    mask = land[::-1].copy()
                    y, x = np.nonzero(mask)
                    ids = (land.ravel().cumsum() - 1).reshape(land.shape)[359 - y, x]
                    shape = (earth_grid_build.MONTHS, len(ids))
                    arrays = dict(
                        mask=mask,
                        pre=np.empty(shape, "f4"),
                        tmp=np.empty(shape, "f4"),
                        pet=np.empty(shape, "f4"),
                        supported=np.ones(shape, bool),
                    )
                if not np.array_equal(mask, land[::-1]):
                    raise ValueError("Grilles CRU non alignées.")
                if kind == "stn":
                    arrays["supported"][pos : pos + count] &= values[:, ids] > 0
                else:
                    arrays[var][pos : pos + count] = values[:, ids] / 10
                del values
        path = pet / f"cru_ts4.10.{start}.{end}.pet.dat.nc.gz"
        if hashlib.sha256(path.read_bytes()).hexdigest() != extra[path.name]["sha256"]:
            raise ValueError("Édition d’évapotranspiration inconnue.")
        assert mask is not None
        potential = land_build.pet_months(path, start, end, mask)
        arrays["pet"][pos : pos + count] = potential
        arrays["supported"][pos : pos + count] &= np.isfinite(potential)
        print(f"CRU-TS {start}–{end}", flush=True)
    return arrays


def boundaries(archive: Path, mask: Mask) -> tuple[Data, Data]:
    if hashlib.sha256(archive.read_bytes()).hexdigest() != earth_reference_build.DIGEST:
        raise ValueError("Limites Natural Earth incompatibles.")
    raw = subprocess.check_output(
        [
            "ogr2ogr",
            "-f",
            "GeoJSON",
            "-select",
            "ISO_A3_EH,NAME_FR,CONTINENT",
            "/vsistdout/",
            "/vsizip/" + str(archive.resolve()),
        ]
    )
    y, x = np.nonzero(mask)
    lon, lat = -179.75 + x * 0.5, 89.75 - y * 0.5
    features = {}
    indices = {}
    for feature in json.loads(raw)["features"]:
        props = feature["properties"]
        iso = props["ISO_A3_EH"]
        if iso == "ATA" or iso == "-99":
            continue
        shape = shapely.geometry.shape(feature["geometry"])
        if iso in features:
            raise ValueError(f"Code pays dupliqué · {iso}")
        features[iso] = dict(
            name=props["NAME_FR"],
            continent=props["CONTINENT"],
            geometry=json.loads(shapely.to_geojson(shapely.set_precision(shape, 0.01))),
        )
        indices[iso] = np.flatnonzero(shapely.contains_xy(shape, lon, lat))
    return features, indices


def deadline(year: int, harvest: int) -> date:
    return date(year - (harvest == 1), (harvest - 2) % 12 + 1, 1)


def footprint(start: Array, end: Array, hectares: Values) -> tuple[Data, Mask, Array]:
    """A single national cutoff, with each pixel starting at its own sowing date."""
    if (
        start.shape != end.shape
        or start.shape != hectares.shape
        or not np.isfinite(hectares).all()
        or np.any(hectares < 0)
        or np.any((hectares > 0) & ((start < 1) | (start > 12) | (end < 1) | (end > 12)))
        or hectares.sum() <= 0
    ):
        raise ValueError("Calendrier ou pondération agricole incompatible.")

    def mode(values: Array, weights: Values) -> int:
        return int(np.bincount(values.astype(int), weights=weights, minlength=13).argmax())

    harvest = mode(end, hectares)
    # Use signed integers. January harvests are already issued in December of N−1.
    sow = start.astype(int) - 12 * (start > end)
    length = harvest - 1 - sow
    keep = (
        (hectares > 0)
        & (np.abs(end.astype(int) - harvest) <= 1)
        & (start != end)
        & (length >= 2)
        & (length <= 11)
    )
    area = float(hectares[keep].sum())
    return (
        dict(
            sow=mode(start[keep], hectares[keep]) if area else None,
            harvest=harvest,
            land_ha=round(float(hectares.sum()), 2),
            selected_ha=round(area, 2),
            share=round(100 * area / float(hectares.sum()), 3),
            cells=int(keep.sum()),
        ),
        keep,
        length[keep],
    )


def track(data: Data, ids: Array, weights: Values, length: Array, harvest: int) -> list[Data]:
    """Match the current season and ten earlier ones *on the same weather cells*."""
    n = len(ids)
    if n == 0:
        return []
    months = np.array([calendar.monthrange(FIRST + i // 12, 1 + i % 12)[1] for i in range(540)])
    size = len(YEARS) + LOOKBACK
    ok = np.ones((size, n), bool)
    temp = np.zeros((size, n))
    rain = np.zeros_like(temp)
    gap = np.zeros_like(temp)
    peak = np.full_like(temp, -np.inf)
    days = np.zeros_like(temp)
    end = (np.arange(1982, 2026) - FIRST) * 12 + harvest - 2
    for lag in range(1, int(length.max()) + 1):
        active = length >= lag
        ix = np.ix_(end - lag, ids[active])
        water = data["pre"][ix]
        heat = data["tmp"][ix]
        ok[:, active] &= data["supported"][ix]
        temp[:, active] += heat * months[end - lag, None]
        days[:, active] += months[end - lag, None]
        rain[:, active] += water
        gap[:, active] += np.maximum(data["pet"][ix] - water, 0)
        peak[:, active] = np.maximum(peak[:, active], heat)
    metrics = dict(temp_c=temp / days, rain_mm=rain, peak_c=peak, deficit_mm=gap)
    result = []
    for i, year in enumerate(YEARS):
        valid = ok[i : i + LOOKBACK + 1].all(axis=0)
        coverage = 100 * weights[valid].sum() / weights.sum()
        cutoff = deadline(year, harvest)
        vals = {}
        offsets = {}
        if valid.sum() >= MIN_CELLS and coverage >= MIN_COVERAGE:
            for k, series in metrics.items():
                avg = np.average(
                    series[i : i + LOOKBACK + 1, valid], axis=1, weights=weights[valid]
                )
                vals[k] = round(float(avg[-1]), 5)
                offsets[k] = round(float(avg[-1] - avg[:-1].mean()), 5)
        result.append(
            dict(
                year=year,
                as_of=cutoff.isoformat(),
                through=(cutoff - timedelta(days=1)).isoformat(),
                cells=int(valid.sum()),
                coverage=round(float(coverage), 3),
                observed=vals or None,
                x=offsets or None,
            )
        )
    return result


def build(data: Data, folder: Path, boundaries_path: Path, output: Path) -> None:
    from orbitrisk.catalog import global_calendar

    calendars, metadata = global_calendar.collect(folder)
    weights = global_calendar.weights(folder)
    mask = data["mask"]
    features, indices = boundaries(boundaries_path, mask)
    crops = {}
    for crop, (start, end) in calendars.items():
        starts, ends, area = start[mask], end[mask], weights[crop][mask]
        countries: Data = {}
        for iso, ix in indices.items():
            if area[ix].sum() <= 0:
                continue
            info, keep, length = footprint(starts[ix], ends[ix], area[ix])
            chosen = ix[keep]
            records = track(data, chosen, area[chosen], length, info["harvest"])
            countries[iso] = dict(calendar=info, series=records)
        crops[crop] = countries
        print(
            crop,
            len(countries),
            sum(any(r["x"] for r in c["series"]) for c in countries.values()),
            flush=True,
        )
    pet = json.loads(land_build.SOURCES.read_bytes())
    meta = dict(
        calendar=metadata,
        countries=dict(url=earth_reference_build.COUNTRIES, sha256=earth_reference_build.DIGEST),
        cru=earth_grid.load()["meta"]["files"],
        pet={k: v for k, v in pet.items() if ".pet." in k},
        min_cells=MIN_CELLS,
        min_coverage=MIN_COVERAGE,
        lookback=LOOKBACK,
    )
    payload = _json(dict(schema=1, meta=meta, features=features, crops=crops))
    print("SHA256", hashlib.sha256(payload).hexdigest())
    output.write_bytes(gzip.compress(payload, mtime=0))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cru", required=True, type=Path)
    cli.add_argument("--pet", required=True, type=Path)
    cli.add_argument("--calendar", required=True, type=Path)
    cli.add_argument("--boundaries", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    args = cli.parse_args()
    build(monthly(args.cru, args.pet), args.calendar, args.boundaries, args.output)
