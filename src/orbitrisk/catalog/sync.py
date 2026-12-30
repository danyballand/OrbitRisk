"""Fetch the pilot's public sources, validate, then publish atomically."""

import argparse
import calendar
import csv
import gzip
import hashlib
import io
import json
import math
import re
from datetime import UTC, date, datetime
from typing import Any
from urllib.request import urlopen

import psycopg
from pydantic import HttpUrl

from orbitrisk.catalog.ingest import Manifest, Row, initialize, parse, save

SLUG = "donnees-climatologiques-de-base-mensuelles"
INDEX = f"https://www.data.gouv.fr/api/1/datasets/{SLUG}/"
BASE = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/MENS/"
FIELDS = {
    "RR": ("precipitation", "Précipitations mensuelles", "mm"),
    "TM": ("temperature", "Température moyenne mensuelle", "°C"),
}


def download(url: str) -> bytes:
    with urlopen(url, timeout=60) as response:
        raw = response.read(32_000_001)
    if len(raw) > 32_000_000:
        raise ValueError("Source exceeds 32 MB")
    return bytes(raw)


def archives(index: dict[str, Any], dept: str, start: int, end: int) -> list[str]:
    years: set[int] = set()
    urls = []
    for resource in index["resources"]:
        url = resource["url"]
        if not url.startswith(BASE):
            continue
        match = re.fullmatch(
            rf"MENSQ_{dept}_(?:previous|latest)-(\d{{4}})-(\d{{4}})\.csv\.gz", url[len(BASE) :]
        )
        if match:
            a, b = map(int, match.groups())
            covered = set(range(max(start, a), min(end, b) + 1))
            if covered & years:
                raise ValueError("Ambiguous climate archives")
            if covered:
                urls.append(url)
                years.update(covered)
    if years != set(range(start, end + 1)):
        raise ValueError("Missing climate archive for requested period")
    return sorted(urls)


def climate(dept: str, start: int, end: int) -> list[tuple[Manifest, list[Row]]]:
    urls = archives(json.loads(download(INDEX)), dept, start, end)
    data: dict[str, list[Row]] = {key: [] for key in FIELDS}
    seen = set()
    for url in urls:
        with gzip.open(io.BytesIO(download(url)), "rt", encoding="utf-8-sig") as stream:
            for record in csv.DictReader(stream, delimiter=";"):
                stamp = record["AAAAMM"]
                year, month = int(stamp[:4]), int(stamp[4:])
                if not start <= year <= end:
                    continue
                day = date(year, month, 1)
                station = record["NUM_POSTE"]
                if not station.startswith(dept) or (station, day) in seen:
                    raise ValueError("Unexpected or duplicate station-month")
                seen.add((station, day))
                for field in FIELDS:
                    if (
                        not record[field]
                        or record["Q" + field] != "1"
                        or int(record["NB" + field] or 0) != calendar.monthrange(year, month)[1]
                    ):
                        continue
                    v = float(record[field])
                    if not math.isfinite(v) or (field == "RR" and v < 0):
                        raise ValueError("Invalid measurement")
                    props = {
                        "station": station,
                        "name": record["NOM_USUEL"],
                        "field": field,
                        "period": "month",
                        "quality": "1",
                        "archive": url,
                    }
                    geometry = {
                        "type": "Point",
                        "coordinates": [float(record["LON"]), float(record["LAT"])],
                    }
                    data[field].append((day, v, props, geometry))
    batches = []
    for field, (topic, title, unit) in FIELDS.items():
        spec = Manifest(
            topic=topic,
            title=title,
            source="Météo-France · MENSQ " + field,
            source_url=HttpUrl(f"https://www.data.gouv.fr/datasets/{SLUG}"),
            license="LO-2.0",
            territory=dept,
            kind="measurement",
            unit=unit,
            start_date=date(start, 1, 1),
            end_date=date(end, 12, 31),
            files=urls,
        )
        batches.append((spec, sorted(data[field], key=lambda r: (str(r[0]), r[2]["station"]))))
    return batches


def towns(dept: str, *, boundaries: bool = False) -> tuple[Manifest, list[Row]]:
    geometry = "contour" if boundaries else "centre"
    url = (
        f"https://geo.api.gouv.fr/departements/{dept}/communes"
        f"?fields=nom,code&format=geojson&geometry={geometry}"
    )
    raw = download(url)
    today = datetime.now(UTC).date()
    spec = Manifest(
        topic="contours_communaux" if boundaries else "centres_communaux",
        title="Contours des communes" if boundaries else "Centres des communes",
        source="API Découpage administratif",
        source_url=HttpUrl(url),
        license="Voir les conditions de l’API Découpage administratif",
        territory=dept,
        kind="vector",
        start_date=today,
        end_date=today,
        files=[url],
    )
    rows = parse(raw, spec)
    types = {"MultiPolygon", "Polygon"} if boundaries else {"Point"}
    if len({r[2]["code"] for r in rows}) != len(rows) or any(
        r[3]["type"] not in types or not r[2]["code"].startswith(dept) for r in rows
    ):
        raise ValueError("Unexpected municipal feature")
    return spec, sorted(rows, key=lambda r: r[2]["code"])


def publish(db: psycopg.Connection[Any], batches: list[tuple[Manifest, list[Row]]]) -> list[str]:
    keys = []
    with db.transaction():
        initialize(db)
        for spec, rows in batches:
            content = json.dumps(
                [spec.model_dump(mode="json"), rows], default=str, allow_nan=False, sort_keys=True
            ).encode()
            keys.append(save(db, spec, rows, hashlib.sha256(content).hexdigest()))
    return keys


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--department", default="33")
    parser.add_argument("--start", type=int, default=2016)
    parser.add_argument("--end", type=int, default=2025)
    parser.add_argument(
        "--source", choices=["climate", "towns", "boundaries", "all"], default="all"
    )
    args = parser.parse_args()
    if (
        not re.fullmatch(r"[0-9]{2}", args.department)
        or not 1950 <= args.start <= args.end < datetime.now(UTC).year
    ):
        parser.error("Use a two-digit department and complete calendar years from 1950")
    try:
        batches = (
            climate(args.department, args.start, args.end)
            if args.source in ("all", "climate")
            else []
        )
        if args.source in ("all", "towns"):
            batches.append(towns(args.department))
        if args.source in ("all", "boundaries"):
            batches.append(towns(args.department, boundaries=True))
        with psycopg.connect("") as db:
            keys = publish(db, batches)
        for key, (spec, rows) in zip(keys, batches, strict=True):
            print(key, spec.topic, len(rows))
    except (OSError, ValueError, TypeError, KeyError, csv.Error, EOFError, psycopg.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
