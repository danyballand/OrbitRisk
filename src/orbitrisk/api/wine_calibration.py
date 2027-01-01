"""Paired weather calibration results, restricted to the authenticated local explorer."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import wine_calibration

router = APIRouter(
    prefix="/v2/wine-calibration/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@router.get("")
def report() -> dict[str, Any]:
    return wine_calibration.report()


@router.get("/export")
def archive() -> Response:
    version = wine_calibration.report()["version"][:10]
    filename = f"orbitrisk-wine-calibration-{version}.zip"
    return Response(
        wine_calibration.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
