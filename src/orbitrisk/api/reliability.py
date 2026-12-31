"""Local, authenticated access to the frozen regional validation results."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import harvest, reliability

router = APIRouter(
    prefix="/v2/reliability", dependencies=[Depends(require_api_key), Depends(local)]
)


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return reliability.report(crop)


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = reliability.report(crop)["version"][:10]
    filename = f"orbitrisk-fiabilite-{crop}-{version}.zip"
    return Response(
        reliability.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
