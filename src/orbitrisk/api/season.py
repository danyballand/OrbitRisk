"""Read-only local access to the seasonal pilot. No remote work on request."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import season

router = APIRouter(prefix="/v2/season", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: season.Crop) -> dict[str, Any]:
    return season.report(crop)


@router.get("/{crop}/image/{code}/{year}/{month}/{half}/{index}.png")
def image(
    crop: season.Crop,
    code: Annotated[str, Path(pattern=r"^[0-9]{2}$")],
    year: Annotated[int, Path(ge=2018, le=2025)],
    month: Annotated[int, Path(ge=3, le=8)],
    half: Annotated[int, Path(ge=1, le=2)],
    index: season.Index,
) -> Response:
    try:
        content = season.image(crop, code, year, month, half, index)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible pour cette sélection.") from exc
    return Response(content, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/{crop}/export")
def archive(crop: season.Crop) -> Response:
    version = season.report(crop)["version"][:10]
    return Response(
        season.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-saison-{crop}-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
