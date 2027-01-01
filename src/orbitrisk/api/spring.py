"""Authenticated local access to July forecasts based on spring weather and imagery."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import harvest, season, spring

router = APIRouter(prefix="/v2/spring", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return spring.report(crop)


@router.get("/{crop}/image/{code}/{year}/{month}/{half}/{index}.png")
def image(
    crop: harvest.Crop,
    code: Annotated[str, Path(pattern=r"^[0-9]{2}$")],
    year: Annotated[int, Path(ge=2022, le=2025)],
    month: Annotated[int, Path(ge=3, le=5)],
    half: Annotated[int, Path(ge=1, le=2)],
    index: season.Index,
) -> Response:
    try:
        raw = spring.image(crop, code, year, month, half, index)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible à cette échéance.") from exc
    return Response(raw, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = spring.report(crop)["version"][:10]
    return Response(
        spring.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-spring-{crop}-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
