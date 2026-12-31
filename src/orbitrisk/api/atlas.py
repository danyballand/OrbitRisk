"""One local regional job per server process, with immutable observations on disk."""

import logging
from threading import Lock, Thread
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import harvest
from orbitrisk.timeseries import atlas, training
from orbitrisk.timeseries.world import Cancelled

router = APIRouter(prefix="/v2/atlas", dependencies=[Depends(require_api_key), Depends(local)])
lock = Lock()
job: dict[str, Any] = {}


def progress(step: int, detail: str) -> None:
    with lock:
        if job.get("stopping"):
            raise Cancelled
        job.update(step=step, detail=detail)


def process(query: atlas.Study) -> None:
    try:
        try:
            result = atlas.collect(query, progress)
        except ValueError as exc:
            with lock:
                job.update(state="error", detail=str(exc))
            return
        with lock:
            if job.get("stopping"):
                raise Cancelled
            job.update(state="saving", detail="Archivage de la grille")
        key = atlas.store(result)
        with lock:
            job.update(state="finished", report=key, detail="Carte disponible")
    except Cancelled:
        with lock:
            job.update(state="cancelled", detail="Analyse annulée")
    except Exception:
        logging.getLogger(__name__).exception("Failed to prepare regional study")
        with lock:
            job.update(
                state="error", detail="Calcul régional interrompu. Vérifiez le stockage local."
            )


@router.post("/job", status_code=202)
def start(query: atlas.Study) -> dict[str, Any]:
    with lock:
        if job.get("state") in {"running", "saving"}:
            raise HTTPException(409, "Une analyse régionale est déjà en cours.")
        job.clear()
        job.update(
            id=uuid4().hex,
            state="running",
            detail="Préparation",
            step=0,
            total=8 if query.site else 5,
        )
        Thread(target=process, args=(query,), daemon=True).start()
        return job.copy()


@router.get("/job")
def status() -> dict[str, Any]:
    with lock:
        return job.copy()


@router.delete("/job/{key}")
def stop(key: str) -> dict[str, Any]:
    with lock:
        if job.get("id") != key or job.get("state") != "running":
            raise HTTPException(409, "Ce calcul n’est plus en cours.")
        job.update(stopping=True, detail="Arrêt après la lecture en cours")
        return job.copy()


@router.get("/reports")
def reports() -> list[dict[str, Any]]:
    return atlas.recent()


@router.get("/reports/{key}")
def report(key: str) -> Response:
    try:
        data = atlas.load(key)
    except (ValueError, OSError, EOFError) as exc:
        raise HTTPException(500, "Rapport local endommagé.") from exc
    if data is None:
        raise HTTPException(404, "Rapport régional introuvable.")
    return Response(data, media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/harvests")
def harvests(crop: harvest.Crop, department: str | None = None) -> dict[str, Any]:
    if department is not None and department not in harvest.DEPARTMENTS:
        raise HTTPException(422, "Code départemental invalide.")
    try:
        return harvest.series(crop, department)
    except (ValueError, OSError) as exc:
        raise HTTPException(500, "Archive des récoltes indisponible ou endommagée.") from exc


@router.get("/training")
def training_data(options: Annotated[training.Options, Query()]) -> dict[str, Any]:
    try:
        return training.build(options)
    except (OSError, EOFError, ValueError, KeyError) as exc:
        logging.getLogger(__name__).exception("Invalid training archive")
        raise HTTPException(500, "Base d’entraînement indisponible ou endommagée.") from exc


@router.get("/training.zip")
def training_zip(options: Annotated[training.Options, Query()]) -> Response:
    dataset = training_data(options)
    name = f"orbitrisk-{options.crop}-{options.target}-{dataset['version'][:10]}.zip"
    return Response(
        training.bundle(dataset),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )
