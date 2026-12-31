"""Local, single-worker national data acquisition and analysis."""

import os
from copy import deepcopy
from threading import Lock, Thread
from typing import Annotated, Any
from urllib.error import HTTPError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from shapely import get_num_coordinates
from shapely.geometry import mapping

from orbitrisk.api.auth import loopback, require_api_key
from orbitrisk.catalog import communes
from orbitrisk.detection.landcover import YEARS
from orbitrisk.detection.national import tiles
from orbitrisk.geo.aoi import geometry_from_feature
from orbitrisk.schemas.request import GeoJSONFeature
from orbitrisk.timeseries import climate, france


def local_runner(request: Request) -> None:
    if os.getenv("ORBITRISK_LOCAL_FRANCE") != "1" or not loopback(request):
        raise HTTPException(403, "Le téléchargement local est désactivé.")


router = APIRouter(
    prefix="/v2/france", dependencies=[Depends(require_api_key), Depends(local_runner)]
)
Code = Annotated[str, Field(pattern=f"^{communes.CODE}$")]
lock = Lock()
job: dict[str, Any] = {}


class Analysis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    codes: list[Code] = Field(default_factory=list, max_length=10)
    area: GeoJSONFeature | None = None
    name: str = Field(default="Zone dessinée", min_length=1, max_length=80)
    family: france.Family
    start: int
    end: int

    @model_validator(mode="after")
    def check_request(self) -> "Analysis":
        years = YEARS if self.family == "land" else climate.YEARS
        if self.start not in years or self.end not in years or self.start >= self.end:
            raise ValueError("Période indisponible.")
        if bool(self.codes) == bool(self.area) or len(set(self.codes)) != len(self.codes):
            raise ValueError("Choisissez une zone ou des communes distinctes.")
        if self.area:
            try:
                zone = geometry_from_feature(self.area.model_dump())
                if get_num_coordinates(zone) > 10000:
                    raise ValueError("Contour trop détaillé.")
                tiles(zone)
            except Exception as exc:
                raise ValueError("Polygone non valide ou trop étendu.") from exc
        return self

    def feature(self, code: str) -> dict[str, Any]:
        if not self.area:
            return communes.boundary(code)
        zone = geometry_from_feature(self.area.model_dump())
        return dict(
            type="Feature",
            geometry=mapping(zone),
            properties=dict(name=self.name.strip() or "Zone dessinée"),
        )


@router.get("/communes")
def search(q: Annotated[str, Query(min_length=2, max_length=90)]) -> dict[str, Any]:
    try:
        return dict(matches=communes.search(q), size=len(communes.directory()))
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(502, "Annuaire communal indisponible.") from exc


@router.get("/communes/{code}")
def detail(code: Code) -> dict[str, Any]:
    try:
        return communes.boundary(code)
    except ValueError as exc:
        raise HTTPException(404, "Contour indisponible.") from exc
    except (OSError, KeyError) as exc:
        raise HTTPException(502, "Service géographique indisponible.") from exc


@router.get("/reports")
def reports() -> list[dict[str, Any]]:
    return france.history()


@router.get("/reports/{key}")
def report(key: str) -> dict[str, Any]:
    result = france.load(key)
    if not result:
        raise HTTPException(404, "Analyse introuvable.")
    return result


class Stopped(Exception):
    pass


def progress(message: str) -> None:
    with lock:
        if job.get("stopping"):
            raise Stopped()
        job["detail"] = message


def process(query: Analysis) -> None:
    try:
        for i, code in enumerate(query.codes or [""]):
            progress("Contour administratif")
            with lock:
                job.update(index=i + 1, current=code or query.name)
            try:
                zone = query.feature(code)
                progress("Vérification de l’historique")
                result = france.analyze(zone, query.family, query.start, query.end, progress)
            except Stopped:
                break
            except Exception as exc:
                if isinstance(exc, HTTPError) and exc.code == 429:
                    reason = "Quota de la source atteint. Réessayez plus tard."
                elif isinstance(exc, ValueError) and query.family == "land":
                    reason = "Contour ou couverture satellite insuffisante."
                elif isinstance(exc, ValueError):
                    reason = "Contour ou série météo incomplète."
                else:
                    reason = "Source ou stockage indisponible. Réessayez."
                with lock:
                    job["errors"].append(dict(name=code or query.name, reason=reason))
                if isinstance(exc, HTTPError) and exc.code == 429:
                    break
            else:
                with lock:
                    job["results"].append(result)
    except Stopped:
        pass
    finally:
        with lock:
            job["state"] = "cancelled" if job.get("stopping") else "finished"


@router.get("/job")
def status() -> dict[str, Any]:
    with lock:
        return deepcopy(job)


@router.post("/job", status_code=202)
def start(query: Analysis) -> dict[str, Any]:
    with lock:
        if job.get("state") == "running":
            raise HTTPException(409, "Un traitement est déjà en cours.")
        job.clear()
        job.update(
            state="running",
            total=len(query.codes) or 1,
            index=1,
            detail="Préparation",
            results=[],
            errors=[],
        )
        Thread(target=process, args=(query,), daemon=True).start()
        return deepcopy(job)


@router.delete("/job")
def stop() -> dict[str, Any]:
    with lock:
        if job.get("state") != "running":
            raise HTTPException(409, "Aucun traitement actif.")
        job["stopping"] = True
        return deepcopy(job)
