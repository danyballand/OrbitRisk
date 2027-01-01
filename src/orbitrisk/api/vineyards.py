"""Loopback access to spring anomalies and the paired vineyard study."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import season, vineyards

router = APIRouter(
    prefix="/v2/vineyards/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@router.get("")
def report() -> dict[str, Any]:
    return vineyards.report()


@router.get("/image/{code}/{year}/{month}/{half}/{index}/{scope}.png")
def image(
    code: Annotated[str, Path(pattern=r"^(?:[0-9]{2}|2[AB])$")],
    year: Annotated[int, Path(ge=2021, le=2025)],
    month: Annotated[int, Path(ge=3, le=5)],
    half: Annotated[int, Path(ge=1, le=2)],
    index: season.Index,
    scope: vineyards.Scope,
) -> Response:
    try:
        raw = vineyards.image(code, year, month, half, index, scope)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible à cette échéance.") from exc
    return Response(raw, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/overlap/{code}/{year}.png")
def overlap(
    code: Annotated[str, Path(pattern=r"^(?:[0-9]{2}|2[AB])$")],
    year: Annotated[int, Path(ge=2021, le=2025)],
) -> Response:
    try:
        raw = vineyards.overlap(code, year)
    except KeyError as exc:
        raise HTTPException(404, "Pas de déclarations comparables pour ce site.") from exc
    return Response(raw, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/export")
def archive() -> Response:
    version = vineyards.report()["version"][:10]
    return Response(
        vineyards.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-vineyards-wine-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
