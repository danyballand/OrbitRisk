"""After forecasting, compare two historical RPG footprints with annual declarations.

Use all ten central windows, regardless of image quality or yield availability.
The current year is a reference for this diagnostic only.
"""

from typing import Any
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import fields
from orbitrisk.catalog.dated_rotation import _overlap
from orbitrisk.catalog.parcel_sites import YEARS
from orbitrisk.catalog.season_metrics import Mask
from orbitrisk.catalog.vine_collect import CENTRES

Data = dict[str, Any]


def _row(department: str, year: int, old: Mask, prior: Mask, current: Mask) -> Data:
    fixed = _overlap(old, current)
    lagged = _overlap(prior, current)
    return dict(
        department=department,
        year=year,
        fixed=fixed,
        lagged=lagged,
        differences_pp={
            k: 100 * (lagged[k] - fixed[k])
            if lagged[k] is not None and fixed[k] is not None
            else None
            for k in ("precision", "recall", "iou")
        },
    )


def overlap() -> list[Data]:
    """Pool pixel counts before taking ratios, then report each centre separately."""
    sites = fields.report("wine")["sites"]
    if len(sites) != 10 or {s["code"] for s in sites} != set(CENTRES):
        raise ValueError("Échantillon des dix centres incompatible.")
    masks: dict[str, dict[int, Mask]] = {}
    with ZipFile(fields.SNAPSHOT) as z:
        for site in sites:
            seasons = site["seasons"]
            if tuple(s["year"] for s in seasons) != YEARS or any(
                season["transform"] != seasons[0]["transform"] or season["crs"] != seasons[0]["crs"]
                for season in seasons
            ):
                raise ValueError("Campagnes ou grilles de comparaison du RPG incompatibles.")
            masks[site["code"]] = {s["year"]: fields._mask(z, s).astype(bool) for s in seasons}
    pooled = {y: np.stack([m[y] for m in masks.values()]) for y in YEARS}
    rows = []
    for year in range(2021, 2026):
        rows.append(_row("all", year, pooled[2018], pooled[year - 2], pooled[year]))
        rows.extend(
            _row(code, year, m[2018], m[year - 2], m[year]) for code, m in sorted(masks.items())
        )
    return rows
