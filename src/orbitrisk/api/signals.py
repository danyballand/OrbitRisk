"""Authenticated access to precomputed weather and satellite signal comparisons."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import harvest, signals

router = APIRouter(prefix="/v2/signals", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return signals.report(crop)


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = signals.report(crop)["version"][:10]
    filename = f"orbitrisk-signaux-{crop}-{version}.zip"
    return Response(
        signals.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
