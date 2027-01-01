"""Local vineyard comparisons, restricted to the authenticated local explorer."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import wine_local

router = APIRouter(
    prefix="/v2/wine-local/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@router.get("")
def report() -> dict[str, Any]:
    return wine_local.report()


@router.get("/export")
def archive() -> Response:
    version = wine_local.report()["version"][:10]
    filename = f"orbitrisk-wine-local-{version}.zip"
    return Response(
        wine_local.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
