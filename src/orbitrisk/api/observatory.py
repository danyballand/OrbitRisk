"""Authenticated local access to climatic, parcel and forecast comparisons."""

import gzip
from functools import lru_cache
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, Header, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import (
    climate_shift,
    crop_robustness,
    earth,
    harvest,
    international,
    land,
    parcel_change,
    preharvest,
    season_yields,
)
from orbitrisk.timeseries import forecast

router = APIRouter(
    prefix="/v2/observatory", dependencies=[Depends(require_api_key), Depends(local)]
)
Single = Literal["climate", "earth", "land", "preharvest", "international"]
Crop = harvest.Crop | international.Crop
Study = Literal["parcels", "reliability", "yields"]


def _data(study: Study, crop: harvest.Crop) -> dict[str, Any]:
    if study == "yields":
        return season_yields.report(crop)
    if study == "parcels":
        return parcel_change.report(crop)
    return crop_robustness.report(crop)


@lru_cache(maxsize=24)
def _body(study: Study | Single, crop: Crop | None, version: str) -> bytes:
    if study == "international":
        data = international.report(cast(international.Crop, crop))
    elif study == "preharvest":
        data = preharvest.report()
    elif study == "land":
        data = land.report()
    elif study == "earth":
        data = earth.report()
    elif study == "climate":
        data = climate_shift.report()
    else:
        assert crop is not None
        data = _data(study, cast(harvest.Crop, crop))
    return forecast._json(data)


@lru_cache(maxsize=24)
def _compressed(study: Study | Single, crop: Crop | None, version: str) -> bytes:
    return gzip.compress(_body(study, crop, version), compresslevel=3, mtime=0)


def _response(study: Study | Single, crop: Crop | None, version: str, encoding: str) -> Response:
    headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
    compress = "gzip" in (v.strip().lower() for v in encoding.split(","))
    if compress:
        headers["Content-Encoding"] = "gzip"
    raw = (_compressed if compress else _body)(study, crop, version)
    return Response(raw, media_type="application/json", headers=headers)


def _zip(name: str, version: str, data: bytes) -> Response:
    filename = f"orbitrisk-{name}-{version[:10]}.zip"
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/climate")
def climate(accept_encoding: str = Header(default="")) -> Response:
    return _response("climate", None, climate_shift.report()["version"], accept_encoding)


@router.get("/climate/export")
def climate_archive() -> Response:
    return _zip("climate", climate_shift.report()["version"], climate_shift.bundle())


@router.get("/earth")
def territories(accept_encoding: str = Header(default="")) -> Response:
    return _response("earth", None, earth.report()["version"], accept_encoding)


@router.get("/earth/export")
def territories_archive() -> Response:
    return _zip("earth", earth.report()["version"], earth.bundle())


@router.get("/land")
def land_report(accept_encoding: str = Header(default="")) -> Response:
    return _response("land", None, land.report()["version"], accept_encoding)


@router.get("/land/export")
def land_archive() -> Response:
    return _zip("land", land.report()["version"], land.bundle())


@router.get("/preharvest")
def preharvest_report(accept_encoding: str = Header(default="")) -> Response:
    return _response("preharvest", None, preharvest.report()["version"], accept_encoding)


@router.get("/preharvest/export")
def preharvest_archive() -> Response:
    return _zip("preharvest", preharvest.report()["version"], preharvest.bundle())


@router.get("/international/{crop}")
def international_report(
    crop: international.Crop, accept_encoding: str = Header(default="")
) -> Response:
    return _response("international", crop, international.report(crop)["version"], accept_encoding)


@router.get("/international/{crop}/export")
def international_archive(crop: international.Crop) -> Response:
    return _zip(
        f"international-{crop}", international.report(crop)["version"], international.bundle(crop)
    )


@router.get("/{study}/{crop}")
def report(study: Study, crop: harvest.Crop, accept_encoding: str = Header(default="")) -> Response:
    return _response(study, crop, _data(study, crop)["version"], accept_encoding)


@router.get("/{study}/{crop}/export")
def archive(study: Study, crop: harvest.Crop) -> Response:
    module = {"parcels": parcel_change, "reliability": crop_robustness, "yields": season_yields}
    data = module[study].bundle(crop)
    return _zip(f"{study}-{crop}", _data(study, crop)["version"], data)
