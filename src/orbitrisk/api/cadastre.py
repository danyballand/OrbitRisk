"""Authenticated comparisons using the spatial extra and the local libpq environment."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse

from orbitrisk.api.auth import require_api_key
from orbitrisk.cadastre.comparison import (
    ComparisonRequest,
    CoverageError,
    Layer,
    compare,
    summary_csv,
)
from orbitrisk.config import get_settings

router = APIRouter(prefix="/v2/cadastre", dependencies=[Depends(require_api_key)])


@router.post("/compare", responses={200: {"content": {"application/geo+json": {}, "text/csv": {}}}})
def compare_coverage(
    request: ComparisonRequest, format: Literal["geojson", "csv"] = "geojson"
) -> Response:
    """Compare two exact cadastral dates inside their shared coverage."""
    try:
        import psycopg
    except ImportError as exc:
        raise HTTPException(503, "Install the spatial extra to compare cadastre releases") from exc
    try:
        with psycopg.connect("", connect_timeout=5) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            conn.execute("SET LOCAL statement_timeout = '120s'")
            collection = compare(conn, request, cache_dir=get_settings().cache_dir / "map")
    except CoverageError as exc:
        raise HTTPException(409, str(exc)) from exc
    except psycopg.errors.QueryCanceled as exc:
        raise HTTPException(504, "Spatial query timed out. Select a smaller area.") from exc
    except psycopg.Error as exc:
        raise HTTPException(503, "Spatial database or comparison unavailable") from exc
    name = f"{request.commune}-{request.layer}-{request.before}-{request.after}.{format}"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    if format == "csv":
        return Response(summary_csv(collection), media_type="text/csv", headers=headers)
    return JSONResponse(collection, media_type="application/geo+json", headers=headers)


@router.get("/features")
def features(
    commune: Annotated[str, Query(pattern=r"^[0-9A-Z]{5}$")],
    edition: date,
    layer: Layer,
    west: float,
    south: float,
    east: float,
    north: float,
) -> Response:
    """Full WGS84 outlines touching a small viewport, never clipped for selection."""
    if not (
        -6 <= west < east <= 10
        and 41 <= south < north <= 52
        and east - west <= 0.18
        and north - south <= 0.14
    ):
        raise HTTPException(422, "Invalid or oversized viewport")
    try:
        import psycopg
    except ImportError as exc:
        raise HTTPException(503, "Install the spatial extra") from exc
    try:
        with psycopg.connect("", connect_timeout=5) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            conn.execute("SET LOCAL statement_timeout = '10s'")
            releases = conn.execute(
                """SELECT id,sha256 FROM orbitrisk.source_release
                   WHERE commune=%s AND edition=%s AND layer=%s""",
                (commune, edition, layer),
            ).fetchall()
            if len(releases) != 1:
                raise HTTPException(409, "Missing or ambiguous release")
            release, digest = releases[0]
            rows = conn.execute(
                """SELECT ordinal, source_id,quality, ST_Area(geom),
                          ST_AsGeoJSON(ST_Transform(geom,4326),15,0)::json
                   FROM orbitrisk.feature_version WHERE release_id=%s AND
                   ST_Intersects(geom,ST_Transform(ST_MakeEnvelope(%s,%s,%s,%s,4326),2154))
                   ORDER BY ordinal LIMIT 5001""",
                (release, west, south, east, north),
            ).fetchall()
            if len(rows) > 5000:
                raise HTTPException(413, "Zoom in to view individual features")
    except psycopg.Error as exc:
        raise HTTPException(503, "Spatial database unavailable") from exc
    return JSONResponse(
        {
            "type": "FeatureCollection",
            "sha256": digest,
            "features": [
                {
                    "type": "Feature",
                    "id": ordinal,
                    "geometry": geom,
                    "properties": {
                        "ordinal": ordinal,
                        "source_id": source_id,
                        "quality": quality,
                        "area_m2": area,
                        "edition": edition.isoformat(),
                        "layer": layer,
                    },
                }
                for ordinal, source_id, quality, area, geom in rows
            ],
        },
        media_type="application/geo+json",
    )


@router.get("/history")
def object_history(
    commune: Annotated[str, Query(pattern=r"^[0-9A-Z]{5}$")],
    edition: date,
    layer: Layer,
    ordinal: Annotated[int, Query(ge=1, le=2147483647)],
) -> Response:
    """Versioned footprint family with separate, unconfirmed candidates."""
    try:
        import psycopg

        from orbitrisk.cadastre.history import history
    except ImportError as exc:
        raise HTTPException(503, "Install the spatial extra") from exc
    try:
        with psycopg.connect("", connect_timeout=5) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            conn.execute("SET LOCAL statement_timeout = '10s'")
            data = history(conn, commune, layer, edition, ordinal)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except psycopg.Error as exc:
        raise HTTPException(503, "Lineage database unavailable") from exc
    return JSONResponse(data, media_type="application/geo+json")
