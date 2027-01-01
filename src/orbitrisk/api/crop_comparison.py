"""Authenticated, localhost-only comparison of yield-loss forecasts."""

import gzip
from functools import lru_cache

from fastapi import APIRouter, Depends, Header, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import crop_comparison, harvest
from orbitrisk.timeseries import forecast

router = APIRouter(
    prefix="/v2/crop-comparison", dependencies=[Depends(require_api_key), Depends(local)]
)


@lru_cache(maxsize=10)
def _body(crop: harvest.Crop, version: str, compressed: bool) -> bytes:
    raw = forecast._json(crop_comparison.report(crop))
    return gzip.compress(raw, compresslevel=3, mtime=0) if compressed else raw


@router.get("/{crop}")
def report(crop: harvest.Crop, accept_encoding: str = Header(default="")) -> Response:
    compressed = "gzip" in (v.strip().lower() for v in accept_encoding.split(","))
    headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
    if compressed:
        headers["Content-Encoding"] = "gzip"
    return Response(
        _body(crop, crop_comparison.report(crop)["version"], compressed),
        media_type="application/json",
        headers=headers,
    )


@router.get("/{crop}/export")
def archive(crop: harvest.Crop) -> Response:
    version = crop_comparison.report(crop)["version"]
    filename = f"orbitrisk-crop-comparison-{crop}-{version[:10]}.zip"
    return Response(
        crop_comparison.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
