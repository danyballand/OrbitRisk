"""Reconstruct complete-day rain and sampled extremes from 48 pinned local SYNOP files."""

import argparse
import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    coverage_weather,
    dated_weather,
    risk_weather,
    season_weather,
    spring_weather,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast

Data = dict[str, Any]


def _day(series: spring_weather.Series, start: datetime) -> Data:
    # Temperature uses the eight 00–21 UTC samples. Rain uses the disjoint
    # (00,03] ... (21,00] intervals and may need a longer measured total.
    temps = []
    missing = []
    for i in range(8):
        t = spring_weather._number(series.get(start + i * spring_weather.STEP, {}).get("t"))
        if t is not None and -70 <= t - 273.15 <= 60:
            temps.append(round(t - 273.15, 3))
        else:
            missing.append(i * 3)
    rain = spring_weather._rain(series, start, 8)
    return dict(
        date=start.date().isoformat(),
        tmin_c=min(temps) if not missing else None,
        tmax_c=max(temps) if not missing else None,
        temp_valid=len(temps),
        temp_missing_utc=missing,
        rain_mm=rain["rain_mm"] if rain["rain_complete"] else None,
        **{k: rain[k] for k in ("rain_valid", "rain_traces", "rain_longer_hours", "rain_gaps")},
    )


def observations() -> tuple[Data, Data]:
    days: Data = {}
    sources: Data = {}
    for year in coverage_weather.YEARS:
        series: dict[str, spring_weather.Series] = {s: {} for s in dated_weather.STATIONS}
        for m in season_weather.MONTHS:
            raw, source = season_weather._read(year, m)
            if (year, m) in ((2015, 3), (2016, 5)):
                raw, source["duplicates_dropped_fields"] = coverage_weather._deduplicate(raw)
            spring_weather._parse(raw, year, m, series)
            sources[f"{year}-{m}"] = source
        start = datetime(year, 3, 1, tzinfo=UTC)
        for station, samples in series.items():
            days[f"{station}-{year}"] = [
                _day(samples, start + timedelta(days=i)) for i in range(122)
            ]
    return days, sources


def build(output: Path = risk_weather.SNAPSHOT, *, verify: bool = False) -> None:
    days, sources = observations()
    body = forecast._json(days)
    manifest = dict(
        schema=1,
        years=coverage_weather.YEARS,
        months=season_weather.MONTHS,
        days_sha256=hashlib.sha256(body).hexdigest(),
        sources=sources,
        station_available=coverage_weather.STATION_AVAILABLE,
        stations={
            key: dict(name=name, lon=lon, lat=lat, url=f"{dated_weather.ISD}{key}0-99999-2018.gz")
            for key, (name, lon, lat) in dated_weather.STATIONS.items()
        },
    )
    contents = {"manifest.json": forecast._json(manifest), "days.json": body}
    if verify:
        with ZipFile(output) as old:
            if old.namelist() != list(contents) or any(
                old.read(k) != v for k, v in contents.items()
            ):
                raise ValueError("Écart avec les séries SYNOP publiées.")
    else:
        with TemporaryDirectory(dir=output.parent) as tmp:
            path = Path(tmp) / output.name
            with ZipFile(path, "w") as archive:
                for k, v in contents.items():
                    save(archive, k, v)
            path.replace(output)
        risk_weather.report.cache_clear()
    print(len(days), "séries journalières sur", len(sources), "éditions SYNOP")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les séries.")
    build(verify=cli.parse_args().verify)
