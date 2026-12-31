"""Authenticated local access to historical alert simulations."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import alerts, harvest

router = APIRouter(prefix="/v2/alerts", dependencies=[Depends(require_api_key), Depends(local)])


@router.get("/{crop}")
def report(crop: harvest.Crop) -> dict[str, Any]:
    return alerts.report(crop)


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = alerts.report(crop)["version"][:10]
    return Response(
        alerts.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-alertes-{crop}-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
