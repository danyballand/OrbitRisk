"""Transactional local imports. No paths or remote fetches accepted via HTTP."""

import csv
import hashlib
import io
import json
import math
from datetime import date
from pathlib import Path
from typing import Any, Literal, Self

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator
from shapely.geometry import shape


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    topic: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    title: str = Field(min_length=1)
    source: str = Field(min_length=1)
    source_url: HttpUrl
    license: str = Field(min_length=1)
    territory: str = Field(min_length=1)
    kind: Literal["vector", "measurement", "raster"]
    unit: str | None = Field(default=None, min_length=1)
    start_date: date
    end_date: date
    files: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("Inverted dates")
        if (self.kind != "vector") != bool(self.unit):
            raise ValueError("Measurements and rasters require a unit")
        return self


Row = tuple[date | None, float | None, dict[str, Any], dict[str, Any]]


def parse(raw: bytes, spec: Manifest) -> list[Row]:
    rows: list[Row] = []
    if spec.kind == "measurement":
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        if reader.fieldnames != ["date", "longitude", "latitude", "value"]:
            raise ValueError("Expected date,longitude,latitude,value")
        for record in reader:
            if None in record or None in record.values():
                raise ValueError("Missing or extra CSV field")
            day = date.fromisoformat(record["date"])
            x, y, v = (float(record[k]) for k in ("longitude", "latitude", "value"))
            if not (-180 <= x <= 180 and -90 <= y <= 90 and math.isfinite(v)):
                raise ValueError("Invalid coordinates or measurement")
            if not spec.start_date <= day <= spec.end_date:
                raise ValueError("Observation outside declared interval")
            rows.append((day, v, {}, {"type": "Point", "coordinates": [x, y]}))
    else:
        doc = json.loads(raw)
        if not isinstance(doc, dict) or "crs" in doc:
            raise ValueError("Expected WGS84 GeoJSON")
        features = doc.get("features") if doc.get("type") == "FeatureCollection" else [doc]
        if not isinstance(features, list):
            raise ValueError("Invalid collection")
        for f in features:
            if not isinstance(f, dict) or f.get("type") != "Feature" or "crs" in f:
                raise ValueError("Expected a GeoJSON Feature")
            geom = f.get("geometry")
            props = f.get("properties")
            if not isinstance(geom, dict) or "crs" in geom or not isinstance(props, dict):
                raise ValueError("Missing geometry or properties")
            g = shape(geom)
            if g.is_empty or not g.is_valid or g.has_z:
                raise ValueError("Invalid or non-2D geometry")
            if "id" in f:
                props = {**props, "_feature_id": f["id"]}
            rows.append((None, None, props, geom))
    if not rows:
        raise ValueError("Empty file")
    return rows


def initialize(db: psycopg.Connection[Any]) -> None:
    db.execute(Path(__file__).with_name("schema.sql").read_text())


def ingest(db: psycopg.Connection[Any], path: Path) -> str:
    spec = Manifest.model_validate_json(path.read_bytes())
    if spec.kind == "raster":
        from orbitrisk.catalog.raster import import_frames

        return import_frames(db, spec, path.parent)
    meta = spec.model_dump(mode="json", exclude={"files"})
    digest = hashlib.sha256(json.dumps(meta, sort_keys=True).encode())
    rows: list[Row] = []
    hashes = set()
    seen = set()
    for filename in spec.files:
        raw = (path.parent / filename).read_bytes()
        checksum = hashlib.sha256(raw).digest()
        if checksum in hashes:
            raise ValueError("Duplicate input file")
        hashes.add(checksum)
        digest.update(checksum)
        for row in parse(raw, spec):
            if row[0] is not None:
                key = (row[0], *row[3]["coordinates"])
                if key in seen:
                    raise ValueError("Duplicate observation for date and location")
                seen.add(key)
            rows.append(row)
    return save(db, spec, rows, digest.hexdigest())


def save(
    db: psycopg.Connection[Any],
    spec: Manifest,
    rows: list[Row],
    checksum: str,
    *,
    allow_empty: bool = False,
) -> str:
    if not rows and not allow_empty:
        raise ValueError("Empty dataset")
    meta = spec.model_dump(mode="json", exclude={"files"})
    with db.transaction():
        result = db.execute(
            """INSERT INTO orbitrisk.dataset
          (topic,title,source,source_url,license,territory,kind,unit,start_date,end_date,sha256)
          VALUES (%(topic)s,%(title)s,%(source)s,%(source_url)s,%(license)s,%(territory)s,
          %(kind)s,%(unit)s,%(start_date)s,%(end_date)s,%(sha256)s)
          ON CONFLICT (sha256) DO NOTHING RETURNING id""",
            {**meta, "sha256": checksum},
        ).fetchone()
        if not result:
            result = db.execute(
                "SELECT id FROM orbitrisk.dataset WHERE sha256=%s", (checksum,)
            ).fetchone()
            if not result:
                raise ValueError("Concurrent import, retry")
        else:
            with db.cursor() as cur:
                cur.executemany(
                    """INSERT INTO orbitrisk.observation
                  (dataset_id,ordinal,observed_on,value,properties,geom)
                  VALUES (%s,%s,%s,%s,%s,ST_GeomFromGeoJSON(%s))""",
                    [
                        (result[0], i, day, v, Jsonb(props), json.dumps(g))
                        for i, (day, v, props, g) in enumerate(rows, 1)
                    ],
                )
        return f"dataset-{result[0]}"
