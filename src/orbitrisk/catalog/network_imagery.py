"""Checked Sentinel-2 observations from the additional vineyard network in May."""

import hashlib
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    fields,
    frost_extra,
    frost_imagery,
    network_collect,
    parcel_rpg,
    risks_sentinel,
    season,
    season_metrics,
    vineyards,
    wine_calendar,
)

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")


def _check_zone(code: str, row: Data, year: int) -> None:
    grid = network_collect.grid(code)
    source = row["rpg"]
    x, y = map(round, parcel_rpg.PROJECT.transform(grid["lon"], grid["lat"]))
    if (
        row["year"] != year
        or row["mask_year"] != year - 2
        or row["mask_key"] != f"masks/{code}-{year}"
        or row["position"] != 0
        or row["crs"] != grid["crs"]
        or row["transform"] != [20, 0, grid["transform"][2], 0, -20, grid["transform"][5]]
        or source["year"] != year - 2
        or source["layer"] != f"RPG.{year - 2}:parcelles_graphiques"
        or source["published"] is not None
        or source["bbox"] != [x - 2050, y - 2050, x + 2050, y + 2050]
        or source["crs"] != parcel_rpg.CRS
        or not source["url"].startswith(parcel_rpg.WFS + "?")
        or len(source["sha256"]) != 64
    ):
        raise ValueError("Grille ou édition des parcelles de vigne incompatible.")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        body = z.read("report.json")
    data: Data = json.loads(body)
    if (
        data["schema"] != 1
        or data["years"] != list(network_collect.YEARS)
        or [s["code"] for s in data["sites"]] != list(network_collect.SITES)
    ):
        raise ValueError("Périmètre du réseau de mai incompatible.")
    return data | dict(version=hashlib.sha256(body).hexdigest())


def load() -> risks_sentinel.Table:
    """Return all clear May observations. Filter the editions later at the fold cutoff."""
    table: risks_sentinel.Table = {}
    data = report()
    with ZipFile(SNAPSHOT) as z:
        sources = json.loads(fields._verified(z, "sources.json", data["sources_sha256"]))
        for key, source in sources.items():
            frost_extra._validate(key, source)
        for site in data["sites"]:
            code = site["code"]
            if (site["name"], site["lon"], site["lat"]) != network_collect.SITES[code]:
                raise ValueError("Centre du site incompatible.")
            for year, row in zip(network_collect.YEARS, site["years"], strict=True):
                _check_zone(code, row, year)
                mask = frost_imagery._mask(z, row)
                grids = frost_imagery._grids(z, row, mask, year)
                halves = set()
                for shot in row["shots"]:
                    proof = sources[shot["scene_id"]]
                    half = 1 if date.fromisoformat(shot["date"]).day <= 15 else 2
                    if (
                        shot["month"] != 5
                        or shot["half"] != half
                        or half in halves
                        or shot["key"] != f"network/{code}-{year}-5-{half}"
                        or shot["date"] != proof["date"]
                        or shot["available"] != proof["available"]
                        or row["pixels"] < season_metrics.MIN_VALID
                    ):
                        raise ValueError("Date ou édition de l’image de vigne incompatible.")
                    halves.add(half)
                    if risks_sentinel._usable(shot, row["pixels"], grids[shot["key"]]):
                        observation = {k: v for k, v in shot.items() if k != "bands_sha256"}
                        observation.update({k: row[k] for k in ("mask_key", "mask_sha256", "crs")})
                        observation.update(lon=site["lon"], lat=site["lat"])
                        table.setdefault((code, year, 5), []).append(observation)
    return table


def image(preview: Data, index: season.Index) -> bytes:
    with ZipFile(SNAPSHOT) as z:
        pixels = wine_calendar._pixels(z, preview)[int(index == "ndmi")]
    return vineyards._png(preview, fields._palette(index)[pixels])
