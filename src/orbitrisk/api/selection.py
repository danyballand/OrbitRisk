"""Authenticated local access to historical model selection and withheld forecasts."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import harvest, selection

router = APIRouter(prefix="/v2/selection", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return selection.report(crop)


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = selection.report(crop)["version"][:10]
    filename = f"orbitrisk-selection-{crop}-{version}.zip"
    return Response(
        selection.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
