"""Authenticated comparisons using the spatial extra and the local libpq environment."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse

from orbitrisk.api.auth import require_api_key
from orbitrisk.cadastre.comparison import ComparisonRequest, CoverageError, compare, summary_csv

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
            collection = compare(conn, request)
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
