"""Authenticated local access to paired whole-window and crop-only Sentinel-2 data."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import fields, harvest, season

router = APIRouter(prefix="/v2/fields", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return fields.report(crop)


@router.get("/{crop}/image/{code}/{year}/{month}/{half}/{index}/{scope}.png")
def image(
    crop: harvest.Crop,
    code: Annotated[str, Path(pattern=r"^[0-9]{2}$")],
    year: Annotated[int, Path(ge=2018, le=2025)],
    month: Annotated[int, Path(ge=3, le=6)],
    half: Annotated[int, Path(ge=1, le=2)],
    index: season.Index,
    scope: fields.Scope,
) -> Response:
    try:
        content = fields.image(crop, code, year, month, half, index, scope)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible pour cette sélection.") from exc
    return Response(content, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = fields.report(crop)["version"][:10]
    filename = f"orbitrisk-fields-{crop}-{version}.zip"
    return Response(
        fields.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
