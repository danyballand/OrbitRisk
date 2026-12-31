"""Build comparable annual municipal land-cover totals in one offline pass."""

import json
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry import shape

from orbitrisk.detection.cover_change import CLASSES, stack
from orbitrisk.detection.landcover import ROOT, YEARS, verified_source

CACHE = Path("data/processed/territories.json")
BOUNDARY = """SELECT max(id) FROM orbitrisk.dataset
WHERE topic='contours_communaux' AND territory='33'"""


def manifest() -> dict[int, dict[str, object]]:
    return {y: verified_source(ROOT / f"{y}.tif", y) for y in YEARS}


def totals(data: dict[str, Any]) -> dict[str, Any]:
    mask = data["common"]
    annual = {}
    for year, tile in zip(data["years"], data["layers"], strict=True):
        counts = np.bincount(tile[mask], minlength=12)
        annual[year] = {k: int(counts[v].sum()) for k, v in CLASSES.items()}
    return dict(
        pixels=int(mask.sum()), excluded=int(data["inside"].sum() - mask.sum()), annual=annual
    )


def main() -> None:
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect("", row_factory=dict_row) as db:
        towns = db.execute(f"""SELECT properties->>'code' AS code,
        ST_AsGeoJSON(geom,12)::json AS geom,d.sha256
        FROM orbitrisk.observation JOIN orbitrisk.dataset d ON dataset_id=d.id
        WHERE dataset_id=({BOUNDARY}) ORDER BY code""").fetchall()
    if not towns:
        raise ValueError("Missing municipal boundaries")
    assets = manifest()
    rows = {}
    for i, town in enumerate(towns):
        if i % 50 == 0:
            print(i, len(towns), flush=True)
        data = stack(shape(town["geom"]), list(YEARS), manifest=assets)
        rows[town["code"]] = totals(data)
    if assets != manifest():
        raise ValueError("Land cover changed during build")
    temp = CACHE.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(boundary=towns[0]["sha256"], assets=assets, rows=rows)))
    temp.replace(CACHE)
    print(CACHE, len(rows))


if __name__ == "__main__":
    main()
