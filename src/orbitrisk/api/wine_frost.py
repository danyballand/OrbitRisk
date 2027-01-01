"""Imagery and parcel statistics restricted to the authenticated local explorer."""

import gzip
from functools import lru_cache

from fastapi import APIRouter, Depends, Header, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import wine_frost
from orbitrisk.timeseries import forecast

router = APIRouter(
    prefix="/v2/wine-frost/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@lru_cache(maxsize=2)
def _body(version: str, compressed: bool) -> bytes:
    raw = forecast._json(wine_frost.report())
    return gzip.compress(raw, compresslevel=3, mtime=0) if compressed else raw


@router.get("")
def report(accept_encoding: str = Header(default="")) -> Response:
    compressed = "gzip" in (item.strip().lower() for item in accept_encoding.split(","))
    headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
    if compressed:
        headers["Content-Encoding"] = "gzip"
    return Response(
        _body(wine_frost.report()["version"], compressed),
        media_type="application/json",
        headers=headers,
    )


@router.get("/export")
def archive() -> Response:
    version = wine_frost.report()["version"][:10]
    filename = f"orbitrisk-wine-frost-{version}.zip"
    return Response(
        wine_frost.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
