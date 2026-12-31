"""Read-only, authenticated discovery and spatial extraction."""

import json
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from statistics import fmean
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.geo.aoi import geometry_from_feature
from orbitrisk.schemas.request import GeoJSONFeature
from orbitrisk.timeseries.catalog import observations, summarize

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
    kind: Literal["vector", "measurement", "raster"] | None = None,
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
        item = db.execute("SELECT key,kind FROM orbitrisk.catalog WHERE key=%s", (key,)).fetchone()
        if not item:
            raise HTTPException(404, "Unknown dataset")
        if key.startswith("cadastre-"):
            sql = """SELECT ST_Extent(ST_Transform(geom,4326)) AS bounds,
                ARRAY[]::date[] AS dates FROM orbitrisk.feature_version WHERE release_id=%s"""
        elif item["kind"] == "raster":
            sql = """SELECT ST_Extent(footprint) AS bounds,
                array_agg(observed_on ORDER BY observed_on)
               AS dates FROM orbitrisk.raster_frame WHERE dataset_id=%s"""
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
        limits = {}
        if item["kind"] == "raster":
            limits = db.execute(
                """SELECT min(value) AS minimum,max(value) AS maximum
                FROM orbitrisk.observation WHERE dataset_id=%s""",
                (int(key.split("-")[1]),),
            ).fetchone()
        return {
            **limits,
            "bbox": [row[k] for k in ("west", "south", "east", "north")]
            if row["west"] is not None
            else None,
            "dates": row["dates"] or [],
        }


@router.get("/{key}/raster/{day}")
def raster_frame(key: str, day: date) -> Response:
    with connection() as db:
        row = db.execute(
            """SELECT geotiff FROM orbitrisk.raster_frame
            WHERE 'dataset-'||dataset_id=%s AND observed_on=%s""",
            (key, day),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Unknown frame")
        return Response(bytes(row["geotiff"]), media_type="image/tiff")


@router.post("/{key}/series")
def series(
    key: str,
    period: Annotated[tuple[date, date], Depends(interval)],
    site: str | None = None,
    area: GeoJSONFeature | None = None,
) -> dict[str, Any]:
    geometry = None
    if area:
        try:
            geometry_from_feature(area.model_dump())
        except (ValueError, TypeError, IndexError) as exc:
            raise HTTPException(422, "Invalid analysis polygon") from exc
        geometry = json.dumps(area.geometry.model_dump())
    with connection() as db:
        item = db.execute("SELECT * FROM orbitrisk.catalog WHERE key=%s", (key,)).fetchone()
        if not item:
            raise HTTPException(404, "Unknown dataset")
        if item["kind"] == "vector":
            raise HTTPException(422, "Expected measurements or a raster")
        start = max(period[0], item["start_date"])
        end = min(period[1], item["end_date"])
        if start > end:
            raise HTTPException(422, "Outside dataset interval")
        identifier = int(key.split("-")[1])
        raster = item["kind"] == "raster"
        dates = []
        if raster:
            dates = [
                r["observed_on"]
                for r in db.execute(
                    """SELECT observed_on
                FROM orbitrisk.raster_frame WHERE dataset_id=%s AND observed_on BETWEEN %s AND %s
                ORDER BY observed_on""",
                    (identifier, start, end),
                )
            ]
        rows = db.execute(
            """SELECT observed_on,value,properties,
            coalesce(properties->>'station',properties->>'name',ST_AsText(geom)) AS site
            FROM orbitrisk.observation WHERE dataset_id=%s AND observed_on BETWEEN %s AND %s
            AND (%s::text IS NULL OR ST_Covers(ST_GeomFromGeoJSON(%s),ST_Centroid(geom)))
            ORDER BY observed_on,ordinal LIMIT 100001""",
            (identifier, start, end, geometry, geometry),
        ).fetchall()
    if len(rows) > 100000:
        raise HTTPException(413, "Narrow the area or date range")
    sites: dict[str, str] = {}
    groups: dict[str, dict[date, float]] = defaultdict(dict)
    for r in rows:
        code = r["site"]
        sites[code] = r["properties"].get("name", code)
        groups[code][r["observed_on"]] = r["value"]
    if not sites:
        raise HTTPException(404, "No observations in this selection")
    if raster:
        sites = {"all": "Moyenne des cellules disponibles", **sites}
    if site is None:
        site = "all" if raster else min(groups, key=lambda k: (-len(groups[k]), sites[k]))
    if site not in sites:
        raise HTTPException(404, "Unknown site")
    if raster:
        by_day: dict[date, list[float]] = defaultdict(list)
        for k, values in groups.items():
            if site == "all" or k == site:
                for day, v in values.items():
                    by_day[day].append(v)
        yearly = item["topic"] == "rain_grid" and len({d.year for d in dates}) == len(dates)
        result = [
            summarize(
                [(d, fmean(by_day[d]) if by_day[d] else None, len(by_day[d])) for d in dates],
                "year" if yearly else "frame",
            )
        ]
    else:
        try:
            result = observations(start, end, groups[site], rows[0]["properties"].get("field"))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    return {"dataset": item, "sites": sites, "site": site, "series": result}


@router.post("/{key}/spatial")
def spatial(
    key: str,
    start: int,
    split: int,
    end: int,
    area: GeoJSONFeature | None = None,
    boundaries: str | None = None,
    secondary: str | None = None,
) -> dict[str, Any]:
    """Compare inclusive start..split and split+1..end on fixed sites."""
    from orbitrisk.timeseries.spatial import compare, histories

    if not (1 <= start <= split < end <= 9999 and end - start < 100):
        raise HTTPException(422, "Expected two adjacent periods within 100 years")
    if secondary == key:
        raise HTTPException(422, "Choose distinct indicators")
    try:
        polygon = geometry_from_feature(area.model_dump()) if area else None
    except (TypeError, IndexError, ValueError) as exc:
        raise HTTPException(422, "Invalid analysis polygon") from exc
    years = range(start, end + 1)
    panels = []
    sources: list[dict[str, Any]] = []
    zones = None
    with connection() as db:
        for dataset in [key] + ([secondary] if secondary else []):
            item = db.execute("SELECT * FROM orbitrisk.catalog WHERE key=%s", (dataset,)).fetchone()
            if not item:
                raise HTTPException(404, "Unknown dataset")
            if (
                item["kind"] == "vector"
                or start < item["start_date"].year
                or end > item["end_date"].year
            ):
                raise HTTPException(422, "Period outside measurement or raster dataset")
            if sources and (item["territory"], item["kind"]) != (
                sources[0]["territory"],
                sources[0]["kind"],
            ):
                raise HTTPException(422, "Incompatible sources")
            if sources and sources[0]["topic"] == item["topic"]:
                raise HTTPException(422, "Choose different indicators")
            sources.append(item)
            identifier = int(dataset.split("-")[1])
            if item["kind"] == "raster":
                dates = [
                    r["observed_on"]
                    for r in db.execute(
                        """SELECT observed_on
                    FROM orbitrisk.raster_frame WHERE dataset_id=%s
                    AND observed_on BETWEEN %s AND %s""",
                        (identifier, date(start, 1, 1), date(end, 12, 31)),
                    )
                ]
                if (
                    len({d.year for d in dates}) != len(dates)
                    or len({(d.month, d.day) for d in dates}) > 1
                ):
                    raise HTTPException(422, "Expected annual grids on the same calendar date")
            rows = db.execute(
                """SELECT observed_on,value,properties,ST_AsGeoJSON(geom,15,0)::json
                  AS geometry,coalesce(properties->>'station',properties->>'name',
                  ST_AsText(geom,17)) AS code FROM orbitrisk.observation
                  WHERE dataset_id=%s AND observed_on BETWEEN %s AND %s
                  ORDER BY ordinal LIMIT 100001""",
                (identifier, date(start, 1, 1), date(end, 12, 31)),
            ).fetchall()
            if len(rows) > 100000:
                raise HTTPException(413, "Too many observations")
            try:
                panels.append(
                    histories(
                        rows,
                        years,
                        item["kind"] == "raster",
                    )
                )
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        if boundaries:
            layer = db.execute(
                "SELECT * FROM orbitrisk.catalog WHERE key=%s", (boundaries,)
            ).fetchone()
            if (
                not layer
                or layer["topic"] != "contours_communaux"
                or layer["kind"] != "vector"
                or layer["territory"] != sources[0]["territory"]
            ):
                raise HTTPException(422, "Incompatible boundaries")
            sources.append(layer)
            zones = db.execute(
                """SELECT properties->>'code' AS code, properties->>'nom' AS name,
                ST_AsGeoJSON(geom,15,0)::json AS geometry FROM orbitrisk.observation
                WHERE dataset_id=%s ORDER BY ordinal""",
                (int(boundaries.split("-")[1]),),
            ).fetchall()
            if len({z["code"] for z in zones}) != len(zones) or any(
                not z["code"]
                or not z["name"]
                or z["geometry"]["type"] not in ("Polygon", "MultiPolygon")
                for z in zones
            ):
                raise HTTPException(422, "Expected uniquely coded municipal polygons")
    result = compare(panels[0], split - start + 1, zones, polygon, panels[1] if secondary else None)
    return {**result, "sources": sources, "start": start, "split": split, "end": end}


@router.get("/{key}/scenes")
def scenes(key: str) -> dict[str, Any]:
    """Dated imagery metadata and the associated candidate boxes."""
    with connection() as db:
        return load_scenes(db, key)


@router.get("/{key}/tracks/{later}")
def tracks(key: str, later: str, threshold: float = Query(0.75, ge=0.4, le=1)) -> dict[str, Any]:
    from orbitrisk.detection.tracking import compare

    with connection() as db:
        first, last = load_scenes(db, key), load_scenes(db, later)
    try:
        return {**compare(first, last, threshold), "datasets": [key, later]}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def load_scenes(db: Any, key: str) -> dict[str, Any]:
    records = db.execute(
        """SELECT dataset_id,metadata FROM orbitrisk.detection_scene
        WHERE 'dataset-'||dataset_id=%s ORDER BY block""",
        (key,),
    ).fetchall()
    if not records:
        raise HTTPException(404, "Unknown detection run")
    rows = db.execute(
        """SELECT ordinal,properties,ST_AsGeoJSON(geom,15,0)::json AS geometry
         FROM orbitrisk.observation WHERE dataset_id=%s ORDER BY ordinal""",
        (records[0]["dataset_id"],),
    ).fetchall()
    return {
        "type": "FeatureCollection",
        "scenes": [r["metadata"] for r in records],
        "features": [
            {
                "type": "Feature",
                "id": r["ordinal"],
                "properties": r["properties"],
                "geometry": r["geometry"],
            }
            for r in rows
        ],
    }


@router.get("/{key}/scenes/{block}")
def scene_image(key: str, block: str) -> Response:
    with connection() as db:
        row = db.execute(
            """SELECT preview FROM orbitrisk.detection_scene
            WHERE 'dataset-'||dataset_id=%s AND block=%s""",
            (key, block),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Unknown detection scene")
        return Response(
            bytes(row["preview"]),
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=3600"},
        )
