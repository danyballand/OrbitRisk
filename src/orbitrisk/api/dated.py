"""Local access to forecasts reconstructed at the start of July."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import dated, harvest, season

router = APIRouter(prefix="/v2/dated", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return dated.report(crop)


@router.get("/{crop}/image/{code}/{year}/{half}/{position}/{index}.png")
def image(
    crop: harvest.Crop,
    code: Annotated[str, Path(pattern=r"^[0-9]{2}$")],
    year: Annotated[int, Path(ge=2022, le=2025)],
    half: Annotated[int, Path(ge=1, le=2)],
    position: Annotated[int, Path(ge=0, le=2)],
    index: season.Index,
) -> Response:
    try:
        raw = dated.image(crop, code, year, half, position, index)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible à cette échéance.") from exc
    return Response(raw, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = dated.report(crop)["version"][:10]
    return Response(
        dated.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-dated-{crop}-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
