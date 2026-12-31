"""Read municipal surveys and optionally run a single local survey process."""

import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Lock, Thread
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from shapely.geometry import shape

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.catalog import connection
from orbitrisk.detection.evidence import evidence
from orbitrisk.detection.grid import plan

router = APIRouter(prefix="/v2/catalog/surveys", dependencies=[Depends(require_api_key)])
lock = Lock()
job: dict[str, Any] = {}


def local(request: Request) -> bool:
    return bool(
        os.getenv("ORBITRISK_LOCAL_SURVEYS") == "1"
        and request.client
        and request.client.host in ("127.0.0.1", "::1")
        and request.url.hostname in ("localhost", "127.0.0.1", "::1")
    )


@router.get("")
def surveys(request: Request) -> dict[str, Any]:
    with connection() as db:
        towns = db.execute("""SELECT properties->>'code' AS code, properties->>'nom' AS name
          FROM orbitrisk.observation WHERE dataset_id=(SELECT max(id) FROM orbitrisk.dataset
          WHERE topic='contours_communaux') ORDER BY name""").fetchall()
        results = db.execute("""SELECT id,summary,sha256 FROM orbitrisk.municipal_survey
             WHERE COALESCE(result->>'target','pool')='pool' ORDER BY id DESC""").fetchall()
    return dict(towns=towns, results=results, local=local(request))


@router.get("/job")
def status() -> dict[str, Any]:
    with lock:
        return job.copy()


@router.get("/plan/{code}")
def estimate(code: str) -> dict[str, int]:
    with connection() as db:
        row = db.execute(
            """SELECT ST_AsGeoJSON(ST_Transform(o.geom,3857),9)::json AS geom
          FROM orbitrisk.dataset d JOIN orbitrisk.observation o ON o.dataset_id=d.id
          WHERE d.topic='contours_communaux' AND o.properties->>'code'=%s
          ORDER BY d.id DESC LIMIT 1""",
            (code,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Unknown municipality")
    cores = plan(shape(row["geom"]))
    return dict(blocks=len(cores) * 2, tiles=len({xy for c in cores for xy in c.tiles()}) * 2)


def worker(code: str) -> None:
    success = False
    try:
        with subprocess.Popen(
            [sys.executable, "-u", "-m", "orbitrisk.detection.survey", code],
            stdout=subprocess.PIPE,
            text=True,
        ) as process:
            assert process.stdout
            for line in process.stdout:
                parts = line.split()
                with lock:
                    if job.get("stopping") and parts and parts[0] != "Survey":
                        process.terminate()
                        break
                    if len(parts) == 5 and parts[0] == code and parts[3] == "/":
                        job["done"] += 1
                    if parts and parts[0] == "Survey":
                        job["id"] = int(parts[1])
            success = process.wait() == 0
    finally:
        with lock:
            job["state"] = (
                "done"
                if success and "id" in job
                else "cancelled"
                if job.get("stopping")
                else "failed"
            )


@router.delete("/job/{code}")
def stop(code: str, request: Request) -> dict[str, Any]:
    if not local(request):
        raise HTTPException(403, "Local runner disabled")
    with lock:
        if job.get("state") != "running" or job["code"] != code:
            raise HTTPException(409, "No matching job")
        job["stopping"] = True
        return job.copy()


@router.post("/job/{code}", status_code=202)
def launch(code: str, request: Request) -> dict[str, Any]:
    if not local(request):
        raise HTTPException(403, "Local runner disabled")
    if len(code) != 5 or not code.isascii() or not code.isdigit():
        raise HTTPException(422, "Expected a numeric INSEE code")
    size = estimate(code)
    with lock:
        if job.get("state") == "running":
            raise HTTPException(409, "Survey already running")
        job.clear()
        job.update(code=code, state="running", done=0, **size)
        Thread(target=worker, args=(code,), daemon=True).start()
        return job.copy()


@router.get("/{survey_id}")
def survey(survey_id: int) -> dict[str, Any]:
    with connection() as db:
        row = db.execute(
            "SELECT result,sha256 FROM orbitrisk.municipal_survey WHERE id=%s", (survey_id,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Unknown survey")
    payload = dict(row)
    path = Path("data/processed/reviews") / f"{row['sha256']}.json"
    if path.is_file():
        model = json.loads(path.read_bytes())
        if (
            model.get("survey_sha256") == row["sha256"]
            and model.get("target") == "pool"
            and row["result"]["code"] not in model["training_codes"]
        ):
            payload["review_model"] = model
    return payload


@router.get("/{survey_id}/photos/{track_id}")
def photos(survey_id: int, track_id: str) -> Response:
    result = survey(survey_id)["result"]
    try:
        png = evidence(result, track_id)
    except KeyError as exc:
        raise HTTPException(404, "Unknown track") from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(409, "Original cached imagery unavailable") from exc
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})
