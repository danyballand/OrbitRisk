"""Authenticated local access to historical crop calendars and satellite trajectories."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import harvest, phenology

router = APIRouter(prefix="/v2/phenology", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return phenology.report(crop)


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = phenology.report(crop)["version"][:10]
    filename = f"orbitrisk-phenology-{crop}-{version}.zip"
    return Response(
        phenology.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
