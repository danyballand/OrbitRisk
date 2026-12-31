"""Descriptive soil drought and concurrent land cover, by municipality."""

import calendar
import json
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog.climate import ROOT
from orbitrisk.detection.cover_change import CLASSES, editions, stack
from orbitrisk.detection.landcover import SOURCE

YEARS = list(range(1991, 2026))


def cell(lat: float, lon: float) -> Path:
    return ROOT / f"{round(lat * 4) / 4:.2f}_{round(lon * 4) / 4:.2f}.json"


def summarize(months: list[dict[str, float]], start: int, end: int) -> list[dict[str, Any]]:
    if len(months) != 420 or start not in YEARS or end not in YEARS or start >= end:
        raise ValueError("Invalid climate series or period")
    ref = np.array([m["soil"] for m in months[:360]]).reshape(30, 12)
    thresholds = np.quantile(ref, 0.2, axis=0)
    means = ref.mean(axis=0)
    rows = []
    for year in range(start, end + 1):
        offset = (year - 1991) * 12
        detail = []
        days = []
        for i, m in enumerate(months[offset : offset + 12]):
            days.append(calendar.monthrange(year, i + 1)[1])
            detail.append(
                dict(
                    **m,
                    month=i + 1,
                    threshold=float(thresholds[i]),
                    anomaly=float(m["soil"] - means[i]),
                    deficit=max(0.0, float(thresholds[i] - m["soil"])),
                )
            )
        rows.append(
            dict(
                year=year,
                months=detail,
                dry=sum(m["deficit"] > 0 for m in detail),
                peak=max(m["deficit"] for m in detail),
                summer=min(m["soil"] for m in detail[5:8]),
                rain=sum(m["rain"] for m in detail),
                balance=sum(m["rain"] - m["et"] for m in detail),
                temp=float(np.average([m["temp"] for m in detail], weights=days)),
            )
        )
    return rows


def associations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    paired = [r for r in rows if "water" in r]
    result: dict[str, Any] = dict(years=[r["year"] for r in paired])
    x = [r["dry"] for r in paired]
    for name in ("water", "vegetation", "built"):
        y = [r[name] for r in paired]
        result[name] = (
            float(np.corrcoef(x, y)[0, 1])
            if len(x) >= 5 and len(set(x)) > 1 and len(set(y)) > 1
            else None
        )
    return result


def report(zone: BaseGeometry, path: Path, start: int, end: int) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError("Climate grid unavailable")
    source = json.loads(path.read_bytes())
    rows = summarize(source.pop("months"), start, end)
    common = sorted(set(editions()).intersection(range(start, end + 1)))
    cover = None
    if common:
        data = stack(zone, common)
        mask = data["common"]
        cover = dict(source=SOURCE, assets=data["sources"], area_ha=int(mask.sum()) / 100)
        for year, tile in zip(common, data["layers"], strict=True):
            pixels = tile[mask]
            for name in ("water", "vegetation", "built"):
                rows[year - start][name] = int(np.isin(pixels, CLASSES[name]).sum()) / 100
    slopes = (
        {
            name: float(np.polyfit(np.arange(len(rows)), [r[name] for r in rows], 1)[0])
            for name in ("temp", "rain", "dry")
        }
        if len(rows) >= 5
        else {}
    )
    return dict(
        source=source,
        cover=cover,
        annual=rows,
        correlations=associations(rows),
        slopes=slopes,
        reference=[1991, 2020],
    )
