"""Single-process local retrieval of historical worldwide observations."""

import logging
import os
from threading import Lock, Thread
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from orbitrisk.api.auth import loopback, require_api_key
from orbitrisk.timeseries import world


def local(request: Request) -> None:
    if os.getenv("ORBITRISK_LOCAL_WORLD") != "1" or not loopback(request):
        raise HTTPException(403, "Ouvrez OrbitRisk avec le lanceur local pour charger les données.")


router = APIRouter(prefix="/v2/world", dependencies=[Depends(require_api_key), Depends(local)])
lock = Lock()
job: dict[str, Any] = {}


def progress(step: int, detail: str) -> None:
    with lock:
        if job.get("stopping"):
            raise world.Cancelled
        job.update(step=step, detail=detail)


def process(query: world.Study) -> None:
    try:
        sites = world.collect(query, progress)
        with lock:
            if job.get("stopping"):
                raise world.Cancelled
            job.update(state="saving", detail="Archivage")
        key = world.store(query, sites)
        with lock:
            job.update(state="finished", report=key, detail="Terminé")
    except world.Cancelled:
        with lock:
            job.update(state="cancelled", detail="Analyse annulée")
    except Exception:
        logging.getLogger(__name__).exception("Failed to prepare local study")
        with lock:
            job.update(state="error", detail="Échec du traitement local. Vérifiez le stockage.")


@router.get("/job")
def status() -> dict[str, Any]:
    with lock:
        return job.copy()


@router.post("/job", status_code=202)
def start(query: world.Study) -> dict[str, Any]:
    with lock:
        if job.get("state") in {"running", "saving"}:
            raise HTTPException(409, "Analyse mondiale déjà en cours.")
        job.clear()
        job.update(
            id=uuid4().hex,
            state="running",
            detail="Préparation",
            step=0,
            total=len(query.sites) * (1 + len(query.scene_years)),
        )
        Thread(target=process, args=(query,), daemon=True).start()
        return job.copy()


@router.delete("/job/{key}")
def stop(key: str) -> dict[str, Any]:
    with lock:
        if job.get("id") != key or job.get("state") != "running":
            raise HTTPException(409, "Cette analyse n’est plus en cours.")
        job.update(stopping=True, detail="Arrêt après la lecture en cours")
        return job.copy()


@router.get("/reports")
def reports() -> list[dict[str, Any]]:
    return world.recent()


@router.get("/reports/{key}")
def report(key: str) -> dict[str, Any]:
    data = world.load(key)
    if data is None:
        raise HTTPException(404, "Analyse introuvable.")
    return data
