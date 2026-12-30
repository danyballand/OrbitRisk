"""Read-only, authenticated discovery and spatial extraction."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from orbitrisk.api.auth import require_api_key

router = APIRouter(prefix="/v2/catalog", dependencies=[Depends(require_api_key)])


@contextmanager
def connection() -> Iterator[Any]:
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise HTTPException(503, "Install the spatial extra") from exc
    try:
        with psycopg.connect("", row_factory=dict_row, connect_timeout=5) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            db.execute("SET LOCAL statement_timeout = '10s'")
            yield db
    except psycopg.errors.QueryCanceled as exc:
        raise HTTPException(504, "Reduce the requested area") from exc
    except psycopg.Error as exc:
        raise HTTPException(503, "Catalog unavailable") from exc


def interval(start: date | None = None, end: date | None = None) -> tuple[date, date]:
    bounds = start or date.min, end or date.max
    if bounds[0] > bounds[1]:
        raise HTTPException(422, "Inverted date range")
    return bounds


@router.get("")
def catalog(
    period: Annotated[tuple[date, date], Depends(interval)],
    topic: str | None = None,
    territory: str | None = None,
    kind: Literal["vector", "measurement"] | None = None,
) -> dict[str, Any]:
    with connection() as db:
        rows = db.execute(
            """SELECT * FROM orbitrisk.catalog
            WHERE start_date<=%s AND end_date>=%s
            AND (%s::text IS NULL OR topic=%s)
            AND (%s::text IS NULL OR territory=%s)
            AND (%s::text IS NULL OR kind=%s)
            ORDER BY topic,territory,start_date,key""",
            (period[1], period[0], topic, topic, territory, territory, kind, kind),
        ).fetchall()
    return {"datasets": rows}


@router.get("/{key}/features")
def features(
    key: str,
    period: Annotated[tuple[date, date], Depends(interval)],
    bbox: str | None = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    after: Annotated[int, Query(ge=0, le=2147483647)] = 0,
) -> JSONResponse:
    try:
        west, south, east, north = (
            map(float, bbox.split(",")) if bbox is not None else (-180, -90, 180, 90)
        )
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(422, "Expected west,south,east,north in WGS84") from exc
    with connection() as db:
        dataset = db.execute("SELECT * FROM orbitrisk.catalog WHERE key=%s", (key,)).fetchone()
        if not dataset:
            raise HTTPException(404, "Unknown dataset")
        params = {
            "id": int(key.split("-")[1]),
            "start": period[0],
            "end": period[1],
            "limit": limit + 1,
            "after": after,
            "west": west,
            "south": south,
            "east": east,
            "north": north,
        }
        rows = []
        if dataset["start_date"] <= period[1] and dataset["end_date"] >= period[0]:
            if key.startswith("cadastre-"):
                sql = """SELECT ordinal,raw_feature->'properties' AS properties,
                    quality, ST_AsGeoJSON(ST_Transform(geom,4326),15,0)::json AS geometry
                    FROM orbitrisk.feature_version
                    WHERE release_id=%(id)s AND ordinal>%(after)s AND geom IS NOT NULL
                    AND ST_Intersects(ST_Transform(geom,4326),
                    ST_MakeEnvelope(%(west)s,%(south)s,%(east)s,%(north)s,4326))
                    ORDER BY ordinal LIMIT %(limit)s"""
            else:
                sql = """SELECT ordinal,properties,observed_on,value,
                    ST_AsGeoJSON(geom,15,0)::json AS geometry
                    FROM orbitrisk.observation
                    WHERE dataset_id=%(id)s AND ordinal>%(after)s
                    AND (observed_on IS NULL OR observed_on BETWEEN %(start)s AND %(end)s)
                    AND ST_Intersects(geom,
                    ST_MakeEnvelope(%(west)s,%(south)s,%(east)s,%(north)s,4326))
                    ORDER BY ordinal LIMIT %(limit)s"""
            rows = db.execute(sql, params).fetchall()
        output = []
        for row in rows[:limit]:
            output.append(
                {
                    "type": "Feature",
                    "id": row["ordinal"],
                    "geometry": row.pop("geometry"),
                    "properties": {"source": row.pop("properties"), **row},
                }
            )
    return JSONResponse(
        jsonable_encoder(
            {
                "type": "FeatureCollection",
                "dataset": dataset,
                "features": output,
                "next_after": rows[limit - 1]["ordinal"] if len(rows) > limit else None,
            }
        ),
        media_type="application/geo+json",
    )


@router.get("/{key}/coverage")
def coverage(key: str) -> dict[str, Any]:
    """Full geographic bounds and actual observation dates, without inferred values."""
    with connection() as db:
        item = db.execute("SELECT key FROM orbitrisk.catalog WHERE key=%s", (key,)).fetchone()
        if not item:
            raise HTTPException(404, "Unknown dataset")
        if key.startswith("cadastre-"):
            sql = """SELECT ST_Extent(ST_Transform(geom,4326)) AS bounds,
                ARRAY[]::date[] AS dates FROM orbitrisk.feature_version WHERE release_id=%s"""
        else:
            sql = """SELECT ST_Extent(geom) AS bounds,
                array_agg(DISTINCT observed_on ORDER BY observed_on)
                    FILTER (WHERE observed_on IS NOT NULL) AS dates
                FROM orbitrisk.observation WHERE dataset_id=%s"""
        row = db.execute(
            """SELECT ST_XMin(bounds) AS west,ST_YMin(bounds) AS south,
            ST_XMax(bounds) AS east,ST_YMax(bounds) AS north,dates FROM ("""
            + sql
            + ") AS coverage",
            (int(key.split("-")[1]),),
        ).fetchone()
        return {
            "bbox": [row[k] for k in ("west", "south", "east", "north")]
            if row["west"] is not None
            else None,
            "dates": row["dates"] or [],
        }
