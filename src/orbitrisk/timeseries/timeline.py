"""One offline playback dataset. A missing year never becomes a zero."""

import json
from typing import Any

from pyproj import Transformer

from orbitrisk.detection.cover_change import CLASSES
from orbitrisk.detection.landcover import YEARS
from orbitrisk.timeseries import climate

PROJECT = Transformer.from_crs(4326, 32630, always_xy=True)
WEATHER = ("dry", "temp", "rain")
POOL_YEARS = (2021, 2024)


def series(
    towns: list[dict[str, Any]],
    cache: dict[str, Any],
    surveys: dict[str, Any],
    grid: dict[str, Any] | None,
) -> dict[str, Any]:
    rows = []
    cells: dict[str, Any] = {}
    years: dict[str, list[int]] = {}
    if cache:
        years.update({key: list(YEARS) for key in CLASSES})
    for town in towns:
        code = town["code"]
        path = climate.cell(town["lat"], town["lon"])
        if path.stem not in cells and path.is_file():
            source = json.loads(path.read_bytes())
            stats = climate.summarize(source["months"], climate.YEARS[0], climate.YEARS[-1])
            x, y = PROJECT.transform(source["lon"], source["lat"])
            cells[path.stem] = dict(
                x=x,
                y=y,
                sha256=source["sha256"],
                values={key: {s["year"]: s[key] for s in stats} for key in WEATHER},
            )
        values: dict[str, Any] = {}
        row = {key: town[key] for key in ("code", "name", "path", "x", "y")}
        rec = cache.get("rows", {}).get(code)
        if rec and rec["pixels"] > 0:
            row["area"] = rec["pixels"] / 100
            for key in CLASSES:
                values[key] = {y: 100 * a[key] / rec["pixels"] for y, a in rec["annual"].items()}
        if code in surveys:
            survey = surveys[code]
            values["pool"] = {
                e["year"]: e["count"]
                for e in survey["summary"]["editions"]
                if e["year"] in POOL_YEARS
            }
            row["survey"] = survey["id"]
        rows.append(dict(**row, cell=path.stem if path.stem in cells else None, values=values))
    if cells:
        years.update({key: climate.YEARS for key in WEATHER})
    if surveys:
        years["pool"] = list(POOL_YEARS)
    return dict(
        rows=rows,
        years=years,
        cells=cells,
        grid=grid,
        boundary=towns[0]["sha256"],
        assets=cache.get("assets", {}),
        crs=32630,
    )
