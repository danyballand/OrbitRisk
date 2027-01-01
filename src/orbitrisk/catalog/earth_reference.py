"""Cross-scale checks against the Atlas and the 28 archived POWER points."""

import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from numpy.typing import NDArray

from orbitrisk.catalog import climate_shift
from orbitrisk.catalog.fields import _verified
from orbitrisk.timeseries import earth_shift
from orbitrisk.timeseries.climate_shift import PROFILES, SPAN

Data = dict[str, Any]
Values = NDArray[np.float64]
SNAPSHOT = Path(__file__).with_suffix(".zip")


def _regional(grid: Data, local: Data, changes: dict[str, Values]) -> Data:
    # Each Atlas pixel spans 1/30°. The stored code names its western and northern edges.
    # Both the 0.5° mask and 2° grid align exactly with these nominal edges.
    x, y = np.array([list(map(int, p.split(":"))) for p in local["codes"]]).T
    r, c = (2700 - y) // 15, (x + 5400) // 15
    cells = (r // 4) * 180 + c // 4
    area = np.asarray(local["km2"])
    layers = {
        k: np.asarray(local[k], dtype=np.float64) for k in ("rain", "temp_short", "temp_long")
    }
    valid = grid["mask"][r, c] & np.isfinite(np.stack(list(layers.values()))).all(axis=(0, 1))
    row = dict(
        name=local["name"],
        version=local["version"],
        area=float(area.sum()),
        common=float(area[valid].sum()),
        coverage=float(area[valid].sum() / area.sum() * 100),
        n=int(valid.sum()),
        total=int(valid.size),
    )
    if not valid.any():
        return dict(**row, cell=None, scores=None)
    w = area[valid]
    ids = cells[valid]
    representative = int(np.bincount(ids, weights=w).argmax())
    scores = {}
    for key, p in PROFILES.items():
        t = layers["temp_" + p["season"]][:, valid]
        rain = layers["rain"][:, valid]
        a = earth_shift._fit(t, p["low"], p["high"], 4)
        b = earth_shift._fit(rain, p["dry"], p["wet"], 400)
        fine = p["weight"] * a + (100 - p["weight"]) * b
        delta = fine[-SPAN:].mean(axis=0) - fine[:SPAN].mean(axis=0)
        scores[key] = dict(
            grid=float(np.average(changes[key].ravel()[ids], weights=w)),
            detail=float(np.average(delta, weights=w)),
        )
    return dict(**row, cell=representative, scores=scores)


def _point(grid: Data, site: Data, changes: dict[str, Values]) -> Data:
    r, c = int((90 - site["lat"]) * 2), int((180 + site["lon"]) * 2)
    cell = (r // 4) * 180 + c // 4
    row = {k: site[k] for k in ("name", "id", "lat", "lon")}
    if not grid["mask"][r, c]:
        return dict(**row, cell=None, coverage=0, scores=None)
    scores = {
        k: dict(grid=float(values.flat[cell]), detail=site["profiles"][k]["change"]["score"])
        for k, values in changes.items()
    }
    return dict(**row, cell=cell, coverage=100, scores=scores)


def comparison(grid: Data, changes: dict[str, Values]) -> tuple[dict[str, str], Data]:
    power = climate_shift.report()
    regions = []
    with ZipFile(SNAPSHOT) as z:
        meta = json.loads(z.read("sources.json"))

        def read(name: str) -> Data:
            data: Data = json.loads(_verified(z, name + ".json", meta["files"][name + ".json"]))
            return data

        names = read("names")
        for key in ("bretagne", "gironde", "marne", "serra"):
            local = read(key)
            if meta["regions"][key] != local["version"]:
                raise ValueError("Édition de l’Atlas incompatible.")
            regions.append(_regional(grid, local, changes))
    points = [_point(grid, p, changes) for p in power["sites"]]
    return names, dict(regions=regions, points=points, power=power["version"], sources=meta)
