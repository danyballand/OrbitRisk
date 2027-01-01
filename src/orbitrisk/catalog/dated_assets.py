"""Read Sentinel-2 edition dates without network access. Only the CLI makes HEAD requests.

The STAC creation, its most recent edit and all four S3 object versions
must predate the cutoff. These dates document the observed versions only.
"""

import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from datetime import UTC, datetime
from email.utils import format_datetime, parsedate_to_datetime
from http.client import HTTPSConnection
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urlsplit

from orbitrisk.catalog import parcel_imagery, season_collect, world_imagery

Data = dict[str, Any]
ROOT = (
    Path(os.getenv("ORBITRISK_ASSETS_CACHE", Path.home() / "Library/Caches/OrbitRisk/dated-assets"))
    / "v1"
)
BANDS = {"red": "B04", "nir": "B08", "swir16": "B11", "scl": "SCL"}
COLLECTION = parcel_imagery.COLLECTION
BASE = world_imagery.HOSTS[COLLECTION]


def _instant(value: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value
    ):
        raise ValueError("Horodatage STAC incomplet.")
    return datetime.fromisoformat(value).astimezone(UTC)


def _urls(item: Data, *, month: int = 5) -> dict[str, str]:
    if type(month) is not int or month not in (3, 4, 5, 6):
        raise ValueError("Mois de campagne hors de la période mars–juin.")
    try:
        day = parcel_imagery._check(item, season=True)
    except (AttributeError, IndexError, KeyError, TypeError) as exc:
        raise ValueError("Scène ou métadonnées des bandes incomplètes.") from exc
    key = item["id"]
    match = re.fullmatch(r"S2[A-C]_(\d{2})([A-Z])([A-Z]{2})_(\d{8})_\d+_L2A", key)
    if not match or match[4] != day.strftime("%Y%m%d") or day.month != month:
        raise ValueError("Identifiant ou date de la scène incompatible avec le mois attendu.")
    path = f"{BASE}{match[1]}/{match[2]}/{match[3]}/{day.year}/{day.month}/{key}/"
    urls = {k: path + code + ".tif" for k, code in BANDS.items()}
    if any(item["assets"][k]["href"] != url for k, url in urls.items()):
        raise ValueError("URL de bande incompatible avec la scène.")
    return urls


def _version(item: Data, record: Data, *, month: int = 5) -> Data:
    urls = _urls(item, month=month)
    key = item["id"]
    if record.get("schema") != 1 or record.get("scene_id") != key:
        raise ValueError("Édition du cache ou scène incompatible.")
    props = item["properties"]
    acquired = _instant(props["datetime"])
    if acquired.date().isoformat() != props["datetime"][:10]:
        raise ValueError("Jour UTC incompatible avec la scène.")
    created, updated = props.get("created"), props.get("updated")
    dates = [_instant(t) for t in (created, updated) if t is not None]
    if len(dates) == 2 and dates[1] < dates[0]:
        raise ValueError("Mise à jour STAC antérieure à la création.")
    assets = record.get("assets", {})
    if not isinstance(assets, dict) or not assets.keys() <= urls.keys():
        raise ValueError("Bandes du cache incompatibles.")
    for band, asset in assets.items():
        if not isinstance(asset, dict) or asset.get("url") != urls[band]:
            raise ValueError("La bande en cache ne correspond pas au catalogue.")
        length = asset.get("content_length")
        tag = asset.get("etag")
        modified = asset.get("last_modified")
        if length is None or tag is None or modified is None:
            continue
        if (
            type(length) is not int
            or length <= 0
            or not isinstance(tag, str)
            or not re.fullmatch(r'"[!#-~]+"', tag)
        ):
            raise ValueError("Taille ou ETag S3 invalide.")
        if not isinstance(modified, str):
            raise ValueError("Date HTTP Last-Modified invalide.")
        stamp = parsedate_to_datetime(modified)
        if stamp.tzinfo != UTC or format_datetime(stamp, usegmt=True) != modified:
            raise ValueError("Date HTTP Last-Modified invalide.")
        dates.append(stamp)
    if any(d < acquired for d in dates):
        raise ValueError("Version antérieure à l’acquisition Sentinel-2.")
    available = max(dates).date().isoformat() if len(dates) == len(BANDS) + 2 else None
    return dict(
        scene_id=key,
        date=acquired.date().isoformat(),
        created=created,
        updated=updated,
        available=available,
        assets=assets,
        collection=COLLECTION,
        url=f"{world_imagery.STAC}/collections/{COLLECTION}/items/{key}",
    )


def evidence(item: Data, *, month: int = 5) -> Data:
    """No fallback to sensing time when even one edition date is unavailable."""
    _urls(item, month=month)
    key = item["id"]
    path = ROOT / f"{key}.json"
    try:
        record = json.loads(path.read_bytes())
    except FileNotFoundError:
        record = dict(schema=1, scene_id=key, assets={})
    return _version(item, record, month=month)


def _fetch(item: Data, *, month: int = 5) -> Data:
    urls = _urls(item, month=month)
    assets = {}
    with closing(HTTPSConnection(urlsplit(BASE).netloc, timeout=20)) as connection:
        for band, url in urls.items():
            connection.request("HEAD", urlsplit(url).path)
            with connection.getresponse() as response:
                response.read()
                if response.status != 200:
                    raise OSError(f"{item['id']} / {band} · HTTP {response.status}")
                assets[band] = dict(
                    url=url,
                    etag=response.headers["ETag"],
                    last_modified=response.headers["Last-Modified"],
                    content_length=int(response.headers.get("Content-Length", "0")),
                )
    return dict(schema=1, scene_id=item["id"], assets=assets)


def collect(item: Data, *, month: int = 5, refresh: bool = False) -> None:
    if not refresh and evidence(item, month=month)["available"] is not None:
        return
    record = _fetch(item, month=month)
    if not _version(item, record, month=month)["available"]:
        raise ValueError(f"{item['id']} · version non datée.")
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / f"{item['id']}.json"
    with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
        tmp.write(json.dumps(record, sort_keys=True).encode())
    Path(tmp.name).replace(path)


def _scenes(*, spring: bool = False) -> dict[str, Data]:
    scenes: dict[str, Data] = {}
    months = (3, 4, 5) if spring else (5,)
    for (code, year), grid in season_collect.grids(fields=True).items():
        folder = season_collect.ROOT / f"{code}-{year}"
        items = json.loads((folder / "index.json").read_bytes())
        slots = season_collect.select(items, year, grid)
        if not slots or len(slots) != len(items):
            raise ValueError(f"{folder} · index Sentinel-2 incompatible.")
        for (month, _), item in slots.items():
            if month in months:
                previous = scenes.setdefault(item["id"], item)
                if _urls(item, month=month) != _urls(previous, month=month) or any(
                    previous["properties"].get(key) != item["properties"].get(key)
                    for key in ("datetime", "created", "updated")
                ):
                    raise ValueError("Versions différentes d’une même scène Sentinel-2.")
    return scenes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 9))
    parser.add_argument("--refresh", action="store_true", help="Relire les versions S3.")
    parser.add_argument("--spring", action="store_true", help="Inclure mars et avril avec mai.")
    args = parser.parse_args()
    scenes = _scenes(spring=args.spring)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [
            pool.submit(
                collect,
                item,
                month=_instant(item["properties"]["datetime"]).month,
                refresh=args.refresh,
            )
            for item in scenes.values()
        ]
        try:
            for job in as_completed(jobs):
                job.result()
        finally:
            for job in jobs:
                job.cancel()
    period = "mars à mai" if args.spring else "mai"
    print(f"{len(scenes)} scènes de {period} vérifiées · {ROOT}")


if __name__ == "__main__":
    main()
