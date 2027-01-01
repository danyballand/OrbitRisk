"""Authenticated loopback access to the metropolitan vineyard experiment."""

from typing import Any

from fastapi import APIRouter, Depends, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import coverage

router = APIRouter(
    prefix="/v2/coverage/wine", dependencies=[Depends(require_api_key), Depends(local)]
)


@router.get("")
def report() -> dict[str, Any]:
    return coverage.report()


@router.get("/export")
def archive() -> Response:
    version = coverage.report()["version"][:10]
    return Response(
        coverage.bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="orbitrisk-coverage-wine-{version}.zip"',
            "Cache-Control": "no-store",
        },
    )
