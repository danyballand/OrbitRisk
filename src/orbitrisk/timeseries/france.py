"""Reproducible local analyses and a durable national archive."""

import gzip
import hashlib
import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal

from shapely.geometry.base import BaseGeometry

from orbitrisk.catalog import climate as provider
from orbitrisk.catalog.communes import ROOT
from orbitrisk.detection.national import Progress, cover
from orbitrisk.geo.aoi import geometry_from_feature
from orbitrisk.timeseries import climate

Family = Literal["land", "climate"]


@contextmanager
def archive() -> Iterator[sqlite3.Connection]:
    ROOT.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(ROOT / "history.sqlite3")
    try:
        with conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY, summary TEXT NOT NULL, payload BLOB NOT NULL)""")
            yield conn
    finally:
        conn.close()


def history() -> list[dict[str, Any]]:
    with archive() as db:
        return [
            json.loads(row[0])
            for row in db.execute("SELECT summary FROM reports ORDER BY rowid DESC")
        ]


def load(key: str) -> dict[str, Any] | None:
    with archive() as db:
        row = db.execute("SELECT payload FROM reports WHERE id=?", (key,)).fetchone()
    if not row:
        return None
    data: dict[str, Any] = json.loads(gzip.decompress(row[0]))
    return data


def weather(zone: BaseGeometry, start: int, end: int, progress: Progress) -> dict[str, Any]:
    point = zone.representative_point()
    path = climate.cell(point.y, point.x)
    if not path.is_file():
        last = max((file.stat().st_mtime for file in provider.ROOT.glob("*.json")), default=0.0)
        while (remaining := last + 95 - time.time()) > 0:
            progress(f"Prochaine requête ERA5 dans {int(remaining) + 1} s")
            time.sleep(min(1.0, remaining))
        progress("Téléchargement ERA5 · 1991–2025")
        path = provider.download(round(point.y * 4) / 4, round(point.x * 4) / 4)
    raw = json.loads(path.read_bytes())
    return dict(
        annual=climate.summarize(raw["months"], start, end),
        lat=raw["lat"],
        lon=raw["lon"],
        sha256=raw["sha256"],
        source=raw["url"],
        reference=[1991, 2020],
    )


def analyze(
    feature: dict[str, Any], family: Family, start: int, end: int, progress: Progress
) -> dict[str, Any]:
    zone = geometry_from_feature(feature)
    identity = json.dumps([1, family, start, end, feature], sort_keys=True, allow_nan=False)
    key = hashlib.sha256(identity.encode()).hexdigest()
    with archive() as db:
        row = db.execute("SELECT summary FROM reports WHERE id=?", (key,)).fetchone()
    if row:
        cached: dict[str, Any] = json.loads(row[0])
        return cached
    data = (
        cover(zone, start, end, progress)
        if family == "land"
        else weather(zone, start, end, progress)
    )
    progress("Archivage")
    props = feature["properties"]
    summary = dict(
        id=key,
        family=family,
        start=start,
        end=end,
        code=props.get("code"),
        name=props["name"],
        created=datetime.now(UTC).isoformat(),
        annual=[{k: v for k, v in year.items() if k != "months"} for year in data["annual"]],
    )
    report = dict(summary, zone=feature, **data)
    payload = gzip.compress(
        json.dumps(report, allow_nan=False, separators=(",", ":")).encode(), compresslevel=4
    )
    with archive() as db:
        db.execute("INSERT INTO reports VALUES (?,?,?)", (key, json.dumps(summary), payload))
    return summary
