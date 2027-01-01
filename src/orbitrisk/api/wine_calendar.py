"""Authenticated local access to historical wine forecasts by date."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import season, wine_calendar

router = APIRouter(
    prefix="/v2/wine-calendar/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@router.get("")
def report() -> dict[str, Any]:
    return wine_calendar.report()


@router.get("/image/{code}/{year}/{horizon}/{month}/{index}.png")
def image(
    code: Annotated[str, Path(pattern=r"^(?:[0-9]{2}|2[AB])$")],
    year: Annotated[int, Path(ge=2021, le=2025)],
    horizon: Annotated[int, Path(ge=5, le=8)],
    month: Annotated[int, Path(ge=3, le=6)],
    index: season.Index,
) -> Response:
    try:
        raw = wine_calendar.image(code, year, horizon, month, index)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible à cette échéance.") from exc
    return Response(raw, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/export")
def archive() -> Response:
    version = wine_calendar.report()["version"][:10]
    return Response(
        wine_calendar.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-wine-calendar-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
