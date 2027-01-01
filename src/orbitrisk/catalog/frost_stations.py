"""Nearest complete temperature series for each annual vineyard window.

Daily minima under shelter are assigned to Météo-France's published dates.
The retained editions are retrospective. Their first issue dates are unknown.
"""

import json
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from pyproj import Geod

from orbitrisk.catalog import fields, wine_calendar

SNAPSHOT = Path(__file__).with_suffix(".zip")
Data = dict[str, Any]
GEOD = Geod(ellps="WGS84")
YEARS = tuple(range(2018, 2026))


@cache
def days(year: int) -> tuple[str, ...]:
    return tuple((date(year, 3, 1) + timedelta(days=i)).isoformat() for i in range(122))


def nearest(window: Data, stations: list[Data]) -> tuple[Data, float]:
    """Screen for complete coverage, then use distance and station ID only."""
    ranked = []
    for s in stations:
        if s["valid"] != 122:
            continue
        _, _, distance = GEOD.inv(window["lon"], window["lat"], s["lon"], s["lat"])
        ranked.append((distance, s["id"], s))
    if not ranked:
        raise ValueError("Aucune station complète sur les 122 jours de mars à juin.")
    metres, _, station = min(ranked, key=lambda item: item[:2])
    return station, round(metres / 1000, 3)


@cache
def metadata() -> Data:
    with ZipFile(SNAPSHOT) as z:
        data: Data = json.loads(z.read("manifest.json"))
    if data["schema"] != 1 or data["calendar_sha256"] != wine_calendar.report()["version"]:
        raise ValueError("Édition des fenêtres viticoles incompatible avec les stations.")
    return data


@cache
def report() -> dict[str, Data]:
    """Return one independent choice per window, keyed by department-year-position."""
    meta = metadata()
    with ZipFile(SNAPSHOT) as z:
        series = json.loads(fields._verified(z, "series.json", meta["series_sha256"]))
    key = "observations.json"
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        windows = json.loads(fields._verified(z, key, wine_calendar.report()["files"][key]))
    result = {}
    for year in YEARS:
        for code in meta["departments"]:
            prefix = f"{code}-{year}"
            for window in windows[prefix]["windows"]:
                station, km = nearest(window, series[str(year)])
                stamp = meta["sources"][station["source"]]["last_modified"][:10]
                if (
                    stamp <= days(year)[-1]
                    or len(station["quality"]) != 122
                    or set(station["quality"]) - {"0", "1"}
                ):
                    raise ValueError("Édition ou contrôle de qualité des températures incohérent.")
                result[f"{prefix}-{window['position']}"] = dict(
                    **{k: station[k] for k in ("id", "name", "lat", "lon", "altitude_m", "source")},
                    distance_km=km,
                    archive_date=stamp,
                    available=None,
                    quality=dict(zip(days(year), station["quality"], strict=True)),
                    minima=dict(zip(days(year), station["minima"], strict=True)),
                )
    return result
