"""One local regional job per server process, with immutable observations on disk."""

import logging
from functools import lru_cache
from threading import Lock, Thread
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.world import local
from orbitrisk.catalog import harvest, parcel_scenes
from orbitrisk.catalog import training as environment
from orbitrisk.timeseries import atlas, backtest, backtest_store, forecast, training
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


fit_lock = Lock()


@lru_cache(maxsize=6)
def _experiment(
    options: training.Options, harvest_version: str, environment_version: str
) -> forecast.Experiment:
    """Bound memory use. Both snapshots are immutable for the life of a cache entry."""
    return forecast.run(options)


def _models(options: training.Options) -> forecast.Experiment:
    try:
        # Multiple tabs may ask for the same fit before the first one finishes.
        with fit_lock:
            return _experiment(options, harvest.load()[1], environment.load().version)
    except forecast.InsufficientData as exc:
        raise HTTPException(422, str(exc)) from exc
    except ImportError as exc:
        raise HTTPException(
            503, "Installez l’option forecast d’OrbitRisk pour entraîner les modèles."
        ) from exc
    except (OSError, EOFError, ValueError, KeyError) as exc:
        logging.getLogger(__name__).exception("Failed to fit agricultural models")
        raise HTTPException(500, "Impossible de préparer ces modèles agricoles.") from exc


@router.get("/forecast")
def forecasts(options: Annotated[training.Options, Query()]) -> dict[str, Any]:
    return _models(options).report


@router.get("/forecast.zip")
def forecast_zip(options: Annotated[training.Options, Query()]) -> Response:
    experiment = _models(options)
    name = (
        f"orbitrisk-modeles-{options.crop}-{options.target}-{experiment.report['version'][:10]}.zip"
    )
    return Response(
        forecast.bundle(experiment),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    department: str = Field(pattern=r"^(?:[0-9]{2}|2[AB])$")
    version: str = Field(pattern=r"^[a-f0-9]{64}$")
    x: dict[str, float] = Field(min_length=1, max_length=16)


@router.post("/forecast/scenario")
def forecast_scenario(
    options: Annotated[training.Options, Query()], scenario: Scenario
) -> dict[str, Any]:
    if scenario.department not in harvest.DEPARTMENTS:
        raise HTTPException(422, "Code départemental invalide.")
    experiment = _models(options)
    if experiment.report["version"] != scenario.version:
        raise HTTPException(409, "La version du modèle a changé. Rechargez les résultats.")
    try:
        return forecast.scenario(experiment, scenario.department, scenario.x)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/backtest")
def backtest_report(options: Annotated[backtest.Options, Query()]) -> dict[str, Any]:
    try:
        return backtest_store.report(options)
    except forecast.InsufficientData as exc:
        raise HTTPException(422, str(exc)) from exc
    except ImportError as exc:
        raise HTTPException(
            503, "Installez l’option forecast d’OrbitRisk pour le backtest."
        ) from exc
    except (OSError, EOFError, ValueError, KeyError) as exc:
        logging.getLogger(__name__).exception("Failed to evaluate rolling forecasts")
        raise HTTPException(500, "Impossible de calculer le backtest.") from exc


@router.get("/backtest.zip")
def backtest_zip(options: Annotated[backtest.Options, Query()]) -> Response:
    result = backtest_report(options)
    name = f"orbitrisk-backtest-{options.crop}-{options.target}-{result['version'][:10]}.zip"
    return Response(
        backtest_store.bundle(result),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/parcel-scenes")
def parcel_report(crop: harvest.Crop = "wheat") -> dict[str, Any]:
    try:
        return parcel_scenes.report(crop)
    except KeyError as exc:
        raise HTTPException(422, "Aucun site pilote pour cette culture.") from exc


@router.get("/parcel-image")
def parcel_image(
    crop: harvest.Crop,
    department: Annotated[str, Query(pattern=r"^(?:[0-9]{2}|2[AB])$")],
    year: Annotated[int, Query(ge=2018, le=2025)],
) -> Response:
    try:
        content = parcel_scenes.image(crop, department, year)
    except KeyError as exc:
        raise HTTPException(404, "Image indisponible pour cette sélection.") from exc
    return Response(content, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.get("/parcel-scenes.zip")
def parcel_archive(crop: harvest.Crop = "wheat") -> Response:
    data = parcel_report(crop)
    name = f"orbitrisk-parcelles-{crop}-{data['version'][:10]}.zip"
    return Response(
        parcel_scenes.bundle(crop),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )
