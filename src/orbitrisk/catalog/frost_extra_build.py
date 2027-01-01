"""Plan, collect and rebuild extra Sentinel-2 dates on the original vineyard grids."""

import argparse
import gzip
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any
from zipfile import ZipFile

import numpy as np
import rasterio
from rasterio.transform import Affine

from orbitrisk.catalog import (
    dated_assets,
    fields,
    frost_extra,
    frost_imagery,
    parcel_imagery,
    season_collect,
    season_metrics,
    wine_calendar,
    wine_frost,
    world_imagery,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.catalog.parcel_sites import SITES
from orbitrisk.timeseries import forecast

Data = dict[str, Any]
ROOT = Path(
    os.getenv("ORBITRISK_FROST_CACHE", Path.home() / "Library/Caches/OrbitRisk/frost-extra")
)
EXAMPLE = {"2021-04-05", "2021-04-08", "2021-04-15"}
EXAMPLE_SITE = "33"
FIRST_DATES, GAP_DAYS = 2, 21
CLEAR_TILE, GAP_TILE, EARLY_GAP_TILE = 5, 35, 45
Job = tuple[tuple[int, int, float, str, str], str, Data, list[Data]]


def catalogue(code: str, year: int, *, fetch: bool) -> list[Data]:
    """Cache the entire response. Never select from a partial catalogue."""
    path = ROOT / "items" / f"{code}-{year}.json.gz"
    if not path.exists() and fetch:
        _, lon, lat = SITES[code]
        items = parcel_imagery._page(lon, lat, year, "03-01", "06-30", wide=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(gzip.compress(forecast._json(items), mtime=0))
        Path(tmp.name).replace(path)
    entries: list[Data] = json.loads(gzip.decompress(path.read_bytes()))
    return entries


def candidates(
    items: list[Data], code: str, year: int, window: Data, frost: list[str]
) -> list[tuple[tuple[int, float, str, str], Data]]:
    """One candidate per new calendar day. Never rank by yield or pixel values."""
    old = {s["date"] for s in window["shots"]}
    events = [date.fromisoformat(d) for d in frost]
    best: dict[date, tuple[tuple[int, float, str, str], Data]] = {}
    for item in items:
        try:
            day = parcel_imagery._check(item, season=True)
            iso = day.isoformat()
            prop = item["properties"]
            if (
                day.year != year
                or day.month > 6
                or iso in old
                or prop["proj:epsg"] != window["crs"]
                or not season_collect.covers(item, window)
            ):
                continue
            parcel_imagery._grid(item, window["lon"], window["lat"])
            dated_assets._urls(item, month=day.month)
            gap = min((abs((day - d).days) for d in events), default=100)
            if day.month > 4 and gap > GAP_DAYS:
                continue
            penalty = (
                (0 if 0 < gap <= GAP_DAYS else 6)
                + prop["eo:cloud_cover"]
                + min(GAP_DAYS, gap) * 0.25
            )
            example = code == EXAMPLE_SITE and iso in EXAMPLE
            updated = prop["updated"]
            dated_assets._instant(updated)
            dated_assets._instant(prop["created"])
            rank = (0 if example else 1, penalty, updated, item["id"])
            if day not in best or rank < best[day][0]:
                best[day] = rank, item
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
            continue
    return sorted(best.values())


def selected(index: int, example: bool, item: Data, episodes: list[Data]) -> bool:
    """Fixed retrospective sampling budget. No local station or harvest information."""
    props = item["properties"]
    cloud = props["eo:cloud_cover"]
    if example or index < FIRST_DATES or cloud <= CLEAR_TILE:
        return True
    day = date.fromisoformat(props["datetime"][:10])
    early = props["updated"][:10] < f"{day.year}-08-01"
    for event in episodes:
        left = (date.fromisoformat(event["start"]) - day).days
        right = (day - date.fromisoformat(event["end"])).days
        if not (1 <= left <= GAP_DAYS or 1 <= right <= GAP_DAYS):
            continue
        if cloud <= GAP_TILE and not event["pairs"]:
            return True
        if cloud <= EARLY_GAP_TILE and early and not any(p["timely"] for p in event["pairs"]):
            return True
    return False


def jobs(*, fetch: bool = False) -> list[Job]:
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        key = "observations.json"
        records = json.loads(fields._verified(z, key, wine_calendar.report()["files"][key]))
    result: list[Job] = []
    for site in wine_frost.report()["sites"]:
        code = site["code"]
        for season in site["seasons"]:
            year = season["year"]
            label = f"{code}-{year}"
            windows = [w for w in records[label]["windows"] if w["shots"]]
            items = catalogue(code, year, fetch=fetch)
            choices = candidates(items, code, year, windows[0], season["frost_dates"])
            for index, (rank, item) in enumerate(choices):
                if not selected(index, rank[0] == 0, item, season["episodes"]):
                    continue
                # Rotate through sites before requesting a second pass in a campaign.
                order = (rank[0], index, rank[1] + (2 if year < 2023 else 0), rank[2], rank[3])
                result.append((order, label, item, windows))
    return sorted(result)


def _path(job: Job) -> Path:
    return ROOT / "scenes" / job[1] / f"{job[2]['id']}.npz"


def _grid(item: Data, window: Data) -> Affine:
    trans = parcel_imagery._grid(item, window["lon"], window["lat"])
    if (
        item["properties"]["proj:epsg"] != window["crs"]
        or [20, 0, trans.c, 0, -20, trans.f] != window["transform"]
    ):
        raise ValueError("Grille Sentinel-2 décalée.")
    return trans


def collect(job: Job) -> None:
    """Download only four COG windows, in their original UTM projection."""
    _, label, item, windows = job
    path = _path(job)
    if path.exists():
        return
    month = parcel_imagery._check(item, season=True).month
    proof = dated_assets._fetch(item, month=month)
    if not dated_assets._version(item, proof, month=month)["available"]:
        raise ValueError("Version Sentinel-2 non datée.")
    arrays: Data = {}
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_TIMEOUT="40",
        GDAL_HTTP_CONNECTTIMEOUT="6",
        GDAL_HTTP_MAX_RETRY="0",
        CPL_VSIL_CURL_USE_HEAD="NO",
    ):
        for band in dated_assets.BANDS:
            resolution = 20 if band in ("scl", "swir16") else 10
            for w in windows:
                if not season_collect.covers(item, w):
                    continue
                arrays[f"{w['position']}-{band}"] = parcel_imagery._band(
                    item["assets"][band]["href"], w["crs"], _grid(item, w), resolution
                )
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        np.savez_compressed(tmp, proof=json.dumps(proof), **arrays)
    Path(tmp.name).replace(path)
    print(label, item["id"], flush=True)


def _calibrate(arrays: Any, item: Data, position: int) -> tuple[Data, Data]:
    bands: Data = {}
    digests = {}
    for band in dated_assets.BANDS:
        raw = arrays[f"{position}-{band}"]
        if raw.shape != (parcel_imagery.SIZE,) * 2 or raw.dtype != (
            np.uint8 if band == "scl" else np.uint16
        ):
            raise ValueError("Type ou dimensions d’une bande incompatible.")
        digests[band] = hashlib.sha256(raw.tobytes()).hexdigest()
        if band == "scl":
            bands[band] = raw
        else:
            scale, offset = world_imagery._calibration(item, band)
            values = raw.astype(np.float64)
            values[raw == 0] = np.nan
            bands[band] = values * scale + offset
    return bands, digests


def _add(job: Job, src: ZipFile, out: ZipFile, items: Data, windows: Data) -> None:
    _, label, item, grids = job
    day = parcel_imagery._check(item, season=True)
    with np.load(_path(job), allow_pickle=False) as arrays:
        proof = json.loads(str(arrays["proof"].item()))
        source = dated_assets._version(item, proof, month=day.month)
        source.update(
            cloud_cover=item["properties"]["eo:cloud_cover"],
            processing_baseline=item["properties"]["s2:processing_baseline"],
            boa_offset_applied=item["properties"].get("earthsearch:boa_offset_applied"),
            calibration={
                k: world_imagery._calibration(item, k) for k in dated_assets.BANDS if k != "scl"
            },
        )
        if not source["available"] or items.setdefault(item["id"], source) != source:
            raise ValueError("Édition des bandes manquante ou incohérente.")
        for w in grids:
            if not season_collect.covers(item, w):
                continue
            _grid(item, w)
            pos = w["position"]
            name = f"{label}-{pos}"
            key = f"extra/{name}-{day}"
            mask = frost_imagery._mask(src, w)
            bands, hashes = _calibrate(arrays, item, pos)
            obs, pixels = season_metrics.measure_maps(mask, **bands)
            raw = pixels.tobytes()
            save(out, key, raw)
            metadata = {k: w[k] for k in ("mask_key", "mask_sha256", "crs", "transform")}
            row = windows.setdefault(name, metadata | dict(shots=[]))
            row["shots"].append(
                dict(
                    **obs,
                    key=key,
                    scene_id=item["id"],
                    date=day.isoformat(),
                    available=source["available"],
                    position=pos,
                    transform=w["transform"],
                    month=day.month,
                    half=1 if day.day <= 15 else 2,
                    fixed=None,
                    bands_sha256=hashes,
                    sha256=hashlib.sha256(raw).hexdigest(),
                )
            )


def build(plan: list[Job], output: Path = frost_extra.SNAPSHOT) -> None:
    if not plan:
        raise ValueError("Aucune acquisition compatible avec les fenêtres de référence.")
    items: Data = {}
    windows: Data = {}
    with TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp) / output.name
        with ZipFile(wine_calendar.SNAPSHOT) as src, ZipFile(dest, "w") as out:
            for job in plan:
                _add(job, src, out, items, windows)
            for row in windows.values():
                row["shots"].sort(key=lambda s: s["date"])
            shots = [s for row in windows.values() for s in row["shots"]]
            clear = [s for s in shots if s["status"] == "ok"]
            summary = dict(
                scenes=len(items),
                shots=len(shots),
                clear=len(clear),
                timely=sum(s["available"] < s["date"][:4] + "-08-01" for s in clear),
                windows=len(windows),
                seasons=len({k[:7] for k in windows}),
                departments=len({k[:2] for k in windows}),
            )
            data = dict(
                schema=1,
                calendar_sha256=wine_calendar.report()["version"],
                frost_sha256=wine_frost.report()["version"],
                policy=dict(
                    retrospective_sampling=True,
                    start="03-01",
                    end="06-30",
                    allow_without_frost_through="04-30",
                    example_days=sorted(EXAMPLE),
                    example_site=EXAMPLE_SITE,
                    first_dates=FIRST_DATES,
                    clear_tile_pct=CLEAR_TILE,
                    gap_tile_pct=GAP_TILE,
                    early_gap_tile_pct=EARLY_GAP_TILE,
                    gap_days=GAP_DAYS,
                ),
                summary=summary,
                windows=windows,
                items=items,
                schedule=[
                    dict(site=key, scene_id=item["id"], order=order) for order, key, item, _ in plan
                ],
            )
            save(out, "report.json", forecast._json(data))
        dest.replace(output)
    frost_extra.report.cache_clear()
    print(summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--collect", action="store_true", help="Récupérer les acquisitions sélectionnées."
    )
    mode.add_argument("--build", action="store_true", help="Relire le cache de la collecte.")
    mode.add_argument("--verify", action="store_true", help="Vérifier le paquet sans réseau.")
    cli.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = cli.parse_args()
    if args.verify:
        frost_extra.verify()
        print(frost_extra.report()["summary"])
    else:
        plan = jobs(fetch=args.collect)
        if args.collect:
            with ThreadPoolExecutor(args.workers) as pool:
                tasks = [pool.submit(collect, job) for job in plan]
                try:
                    for task in as_completed(tasks):
                        task.result()
                finally:
                    for pending in tasks:
                        pending.cancel()
        else:
            build(plan)
