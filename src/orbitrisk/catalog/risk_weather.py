"""Issue-date slices of the frozen three-hourly SYNOP observations."""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    coverage_weather,
    dated_weather,
    fields,
    season_weather,
    spring_weather,
)

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")
HORIZONS = tuple(m + 2 for m in season_weather.MONTHS)


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        raw = z.read("manifest.json")
        data: Data = json.loads(raw)
        if (
            data["schema"] != 1
            or data["years"] != list(coverage_weather.YEARS)
            or data["months"] != list(season_weather.MONTHS)
            or set(data["stations"]) != set(dated_weather.STATIONS)
            or data["station_available"] != coverage_weather.STATION_AVAILABLE
        ):
            raise ValueError("Édition des séries journalières SYNOP incompatible.")
        rows = json.loads(fields._verified(z, "days.json", data["days_sha256"]))
    return data | dict(series=rows, version=hashlib.sha256(raw).hexdigest())


def _edition(source: Data, year: int, month: int) -> str:
    through = datetime(year, month + 1, 1, tzinfo=UTC) - spring_weather.STEP
    modified = source.get("modified")
    available = source.get("available")
    if not modified or not available or source["observed_through"] != through.isoformat():
        raise ValueError("Édition ou échéance SYNOP manquante ou incohérente.")
    stamp = datetime.fromisoformat(modified)
    if stamp.tzinfo != UTC or stamp < through or date.fromisoformat(available) < through.date():
        raise ValueError("Édition SYNOP non datée en UTC ou antérieure aux observations.")
    return max(available, stamp.date().isoformat())


def project(station: str, year: int, horizon: int) -> Data:
    """Expose March to M−2 only. The last midnight belongs to the unavailable next month."""
    if (
        station not in dated_weather.STATIONS
        or type(year) is not int
        or year not in coverage_weather.YEARS
        or type(horizon) is not int
        or horizon not in HORIZONS
    ):
        raise ValueError("Station, année ou échéance SYNOP inconnue.")
    data = report()
    sources = [data["sources"][f"{year}-{m}"] for m in range(3, horizon - 1)]
    start = date(year, 3, 1)
    count = (date(year, horizon - 1, 1) - start).days
    days = [d.copy() for d in data["series"][f"{station}-{year}"][:count]]
    if len(days) != count or any(
        d["date"] != (start + timedelta(days=i)).isoformat() for i, d in enumerate(days)
    ):
        raise ValueError("Calendrier journalier incomplet ou désordonné.")
    days[-1].update(rain_mm=None, rain_valid=0, rain_traces=0, rain_longer_hours={}, rain_gaps=[])
    return dict(
        station=station,
        year=year,
        horizon=horizon,
        days=days,
        sources=sources,
        station_available=data["station_available"],
        available=max(
            data["station_available"], *(_edition(s, year, m) for m, s in enumerate(sources, 3))
        ),
    )
