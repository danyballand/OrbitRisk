"""Local versioned comparison with on-demand matched Sentinel-2 pixels."""

import gzip
from functools import lru_cache

from fastapi import APIRouter, Depends, Header, HTTPException, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import wine_stations
from orbitrisk.timeseries import forecast

router = APIRouter(
    prefix="/v2/wine-stations/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@lru_cache(maxsize=16)
def _body(version: str, identifier: str | None, compressed: bool) -> bytes:
    raw = wine_stations.pair(identifier) if identifier else forecast._json(wine_stations.report())
    return gzip.compress(raw, compresslevel=3, mtime=0) if compressed else raw


def _response(encoding: str, identifier: str | None = None) -> Response:
    compressed = "gzip" in (item.strip().lower() for item in encoding.split(","))
    headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
    if compressed:
        headers["Content-Encoding"] = "gzip"
    try:
        body = _body(wine_stations.report()["version"], identifier, compressed)
    except KeyError as exc:
        raise HTTPException(404, "Paire de prises de vue inconnue.") from exc
    return Response(body, media_type="application/json", headers=headers)


@router.get("")
def report(accept_encoding: str = Header(default="")) -> Response:
    return _response(accept_encoding)


@router.get("/pairs/{identifier}")
def pair(identifier: str, accept_encoding: str = Header(default="")) -> Response:
    return _response(accept_encoding, identifier)


@router.get("/export")
def archive() -> Response:
    filename = f"orbitrisk-wine-stations-{wine_stations.report()['version'][:10]}.zip"
    return Response(
        wine_stations.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
