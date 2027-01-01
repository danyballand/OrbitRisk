"""Historical decision curves, restricted to the authenticated local explorer."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import wine_models

router = APIRouter(
    prefix="/v2/wine-models/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@router.get("")
def report() -> dict[str, Any]:
    return wine_models.report()


@router.get("/export")
def archive() -> Response:
    version = wine_models.report()["version"][:10]
    return Response(
        wine_models.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-wine-models-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
