"""Authenticated local access to the vineyard soil and satellite comparison."""

import gzip
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import season, wine_fusion
from orbitrisk.timeseries import forecast

router = APIRouter(
    prefix="/v2/wine-fusion/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@lru_cache(maxsize=2)
def _body(version: str, compressed: bool) -> bytes:
    raw = forecast._json(wine_fusion.report())
    return gzip.compress(raw, compresslevel=3, mtime=0) if compressed else raw


@router.get("")
def report(accept_encoding: str = Header(default="")) -> Response:
    compressed = "gzip" in (v.strip().lower() for v in accept_encoding.split(","))
    headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
    if compressed:
        headers["Content-Encoding"] = "gzip"
    return Response(
        _body(wine_fusion.report()["version"], compressed),
        media_type="application/json",
        headers=headers,
    )


@router.get("/export")
def archive() -> Response:
    filename = f"orbitrisk-wine-fusion-{wine_fusion.report()['version'][:10]}.zip"
    return Response(
        wine_fusion.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/image/{code}/{year}/{horizon}/{panel}/{index}.png")
def image(
    code: Annotated[str, Path(pattern=r"^(?:[0-9]{2}|2[AB])$")],
    year: Annotated[int, Path(ge=2021, le=2025)],
    horizon: Annotated[int, Path(ge=5, le=8)],
    panel: Literal["dated", "combined"],
    index: season.Index,
) -> Response:
    try:
        raw = wine_fusion.image(code, year, horizon, panel, index)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible à cette échéance.") from exc
    return Response(raw, media_type="image/png", headers={"Cache-Control": "private, no-cache"})
