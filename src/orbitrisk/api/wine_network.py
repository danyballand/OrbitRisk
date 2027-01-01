"""Authenticated local access to the expanded vineyard network."""

import gzip
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import season, wine_network
from orbitrisk.timeseries import forecast

router = APIRouter(
    prefix="/v2/wine-network/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@lru_cache(maxsize=2)
def _body(version: str, compressed: bool) -> bytes:
    raw = forecast._json(wine_network.report())
    return gzip.compress(raw, compresslevel=3, mtime=0) if compressed else raw


@router.get("")
def report(accept_encoding: str = Header(default="")) -> Response:
    compressed = "gzip" in (v.strip().lower() for v in accept_encoding.split(","))
    headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
    if compressed:
        headers["Content-Encoding"] = "gzip"
    return Response(
        _body(wine_network.report()["version"], compressed),
        media_type="application/json",
        headers=headers,
    )


@router.get("/export")
def archive() -> Response:
    filename = f"orbitrisk-wine-network-{wine_network.report()['version'][:10]}.zip"
    return Response(
        wine_network.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/image/{code}/{year}/{panel}/{index}.png")
def image(
    code: Annotated[str, Path(pattern=r"^(?:[0-9]{2}|2[AB])$")],
    year: Annotated[int, Path(ge=2018, le=2025)],
    panel: Literal["dated", "retrospective"],
    index: season.Index,
) -> Response:
    try:
        raw = wine_network.image(code, year, panel, index)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible à cette échéance.") from exc
    return Response(raw, media_type="image/png", headers={"Cache-Control": "private, no-cache"})
