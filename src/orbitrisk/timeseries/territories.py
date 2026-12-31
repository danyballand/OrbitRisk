"""Cross-sectional comparison with explicit units of observation."""

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

import numpy as np

from orbitrisk.detection.cover_change import CLASSES
from orbitrisk.timeseries import climate

Primary = Literal["built", "vegetation", "trees", "water", "pool"]
Secondary = Literal["built", "vegetation", "trees", "water", "dry", "temp", "rain"]


def weather(path: Path, start: int, end: int) -> dict[str, Any]:
    if not path.is_file():
        return {}
    raw = json.loads(path.read_bytes())
    series = climate.summarize(raw["months"], start, end)
    return dict(
        dry=sum(y["dry"] for y in series),
        temp=series[-1]["temp"] - series[0]["temp"],
        rain=series[-1]["rain"] - series[0]["rain"],
        sha256=raw["sha256"],
    )


def change(record: dict[str, Any], key: str, start: int, end: int, relative: bool) -> float:
    annual = record["annual"]
    delta = int(annual[str(end)][key] - annual[str(start)][key])
    return delta * 100 / int(record["pixels"]) if relative else delta / 100


def statistics(rows: list[dict[str, Any]], grouped: bool, pools: bool) -> dict[str, Any]:
    values = [r["x"] for r in rows if r["x"] is not None]
    fences = None
    if len(values) >= 10:
        q1, q3 = np.quantile(values, [0.25, 0.75])
        if q3 > q1:
            margin = 1.5 * (q3 - q1)
            fences = [float(q1 - margin), float(q3 + margin)]
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        r["outlier"] = bool(fences and r["x"] is not None and not fences[0] <= r["x"] <= fences[1])
        if r["x"] is not None and r["y"] is not None:
            groups[r["cell"] if grouped else r["code"]].append(r)
    points = [
        dict(id=k, x=float(np.mean([r["x"] for r in v])), y=v[0]["y"], codes=[r["code"] for r in v])
        for k, v in groups.items()
    ]
    x = [p["x"] for p in points]
    y = [p["y"] for p in points]
    rho = None
    if not pools and len(points) >= 5 and len(set(x)) > 1 and len(set(y)) > 1:
        rho = float(np.corrcoef(x, y)[0, 1])
    return dict(points=points, r=rho, fences=fences, grouped=grouped)


def compare(
    towns: list[dict[str, Any]],
    records: dict[str, Any],
    surveys: dict[str, Any],
    x: Primary,
    y: Secondary,
    start: int,
    end: int,
    relative: bool,
) -> dict[str, Any]:
    grouped = y not in CLASSES
    cells: dict[str, dict[str, Any]] = {}
    rows = []
    for t in towns:
        code = t["code"]
        path = climate.cell(t["lat"], t["lon"])
        if grouped and path.stem not in cells:
            cells[path.stem] = weather(path, start, end)
        cell = cells.get(path.stem, {})
        row: dict[str, Any] = dict(
            code=code,
            name=t["name"],
            path=t["path"],
            x=None,
            y=cell.get(y),
            cell=path.stem if cell else None,
        )
        if x == "pool":
            if code in surveys:
                survey = surveys[code]
                summary = survey["summary"]
                counts = {e["year"]: e["count"] for e in summary["editions"]}
                row.update(
                    x=counts[end] - counts[start],
                    before=counts[start],
                    after=counts[end],
                    survey=survey["id"],
                    area=summary["covered_m2"] / 10000,
                )
        elif code in records:
            rec = records[code]
            row.update(
                x=change(rec, x, start, end, relative),
                area=rec["pixels"] / 100,
                excluded=rec["excluded"] / 100,
            )
            if not grouped:
                row["y"] = change(rec, y, start, end, relative)
        rows.append(row)
    return dict(
        rows=rows,
        **statistics(rows, grouped, x == "pool"),
        climate={k: v["sha256"] for k, v in cells.items() if v},
    )
