"""Resumable municipal pool or solar survey on aligned, padded IGN imagery."""

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
import psycopg
import sklearn
from psycopg.types.json import Jsonb
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform, unary_union
from sklearn.ensemble import ExtraTreesClassifier

from orbitrisk.catalog.ingest import initialize
from orbitrisk.detection.evidence import digest
from orbitrisk.detection.evidence import signature as fingerprint
from orbitrisk.detection.grid import SPAN, Core, plan
from orbitrisk.detection.imagery import ORIGIN, PITCH, ROOT, tile
from orbitrisk.detection.model import THRESHOLD, Image, method_for
from orbitrisk.detection.pipeline import LABELS, SOURCE, detect, fit
from orbitrisk.detection.tracking import Record, groups

CACHE = Path("data/cache/municipal")
VERSION = "orbitrisk.municipal.v1"
gps = Transformer.from_crs(3857, 4326, always_xy=True).transform
metric = Transformer.from_crs(3857, 2154, always_xy=True).transform


def read_tile(request: tuple[int, int, int]) -> bytes:
    year, x, y = request
    for attempt in range(3):
        try:
            path = tile(year, x, y)
            blob = path.read_bytes()
            if not blob.startswith(b"\xff\xd8") or not blob.endswith(b"\xff\xd9"):
                raise ValueError(f"Corrupt tile {path}")
            return blob
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("Unreachable")


def mosaic(core: Core, blobs: list[bytes]) -> Image:
    rgb = np.empty((3, (core.h + 2) * 256, (core.w + 2) * 256), dtype=np.uint8)
    for i, blob in enumerate(blobs):
        y, x = divmod(i, core.w + 2)
        with MemoryFile(blob) as mem, mem.open() as src:
            patch = src.read()
        if patch.shape != (3, 256, 256) or np.ptp(patch) == 0:
            raise ValueError(f"No imagery at {core.key}")
        rgb[:, y * 256 : y * 256 + 256, x * 256 : x * 256 + 256] = patch
    return rgb


def scan(
    core: Core, year: int, model: ExtraTreesClassifier, training: str, target: str = "pool"
) -> Record:
    (ROOT / str(year)).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        blobs = list(pool.map(read_tile, [(year, x, y) for x, y in core.tiles()]))
    signature = fingerprint(
        dict(
            version=VERSION,
            method=method_for(target),
            training=training,
            sklearn=sklearn.__version__,
        ),
        year,
        core,
        blobs,
    )
    dest = CACHE / f"{signature}.json"
    if dest.exists():
        return dict(json.loads(dest.read_bytes()))
    rgb = mosaic(core, blobs)
    t = from_origin((core.x - 1) * SPAN - ORIGIN, ORIGIN - (core.y - 1) * SPAN, PITCH, PITCH)
    scene = detect(
        model,
        training,
        year,
        core.key,
        (rgb, t, hashlib.sha256(rgb.tobytes()).hexdigest()),
        include_preview=False,
        target=target,
    )
    features = [
        dict(type="Feature", properties=p, geometry=g)
        for _, _, p, g in scene.rows
        if core.owns(p["box"])
    ]
    result = dict(signature=signature, features=features)
    CACHE.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=CACHE, delete=False) as tmp:
        json.dump(result, tmp)
    Path(tmp.name).replace(dest)
    return result


def summarize(
    geom: BaseGeometry, cores: list[Core], runs: dict[int, dict[str, Record]], threshold: float
) -> Record:
    common = [c for c in cores if all(c.key in run for run in runs.values())]
    if not common:
        raise ValueError("No common imagery across the requested years")
    covered = (
        geom
        if len(common) == len(cores)
        else geom.intersection(unary_union([c.extent() for c in common]))
    )
    footprint = transform(gps, covered)
    area = transform(metric, geom).area
    shared = transform(metric, covered).area
    candidates = {}
    editions = []
    for year, run in sorted(runs.items()):
        selected = [
            f
            for c in common
            for f in run[c.key]["features"]
            if footprint.covers(shape(f["geometry"]).centroid)
        ]
        candidates[year] = selected
        total = sum(f["properties"]["score"] >= threshold for f in selected)
        editions.append(
            dict(year=year, count=total, missing=[c.key for c in cores if c.key not in run])
        )
    comparisons = []
    for a, b in combinations(candidates, 2):
        tracks = groups(
            dict(block=f"{a}-{b}", footprint=mapping(footprint)),
            [candidates[a], candidates[b]],
            threshold,
        )
        counts = {
            k: sum(f["properties"]["status"] == k for f in tracks)
            for k in ("persistent", "appeared", "disappeared", "uncertain")
        }
        comparisons.append(dict(start=a, end=b, counts=counts, features=tracks))
    return dict(
        area_m2=round(area),
        covered_m2=round(shared),
        cores=len(cores),
        common=len(common),
        boundary=mapping(transform(gps, geom)),
        coverage=mapping(footprint),
        editions=editions,
        threshold=threshold,
        comparisons=comparisons,
    )


def boundary(db: Any, code: str) -> tuple[int, str, str, BaseGeometry]:
    row = db.execute(
        """SELECT d.id,d.sha256,o.properties->>'nom',ST_AsGeoJSON(ST_Transform(o.geom,3857),9)::json
    FROM orbitrisk.dataset d JOIN orbitrisk.observation o ON o.dataset_id=d.id
    WHERE d.topic='contours_communaux' AND o.properties->>'code'=%s ORDER BY d.id DESC LIMIT 1""",
        (code,),
    ).fetchone()
    if not row:
        raise ValueError(f"Unknown commune {code}. Import administrative contours first.")
    return row[0], row[1], row[2], shape(row[3])


def publish(db: Any, boundary_id: int, result: Record) -> int:
    summary = {
        k: result[k]
        for k in (
            "code",
            "name",
            "editions",
            "area_m2",
            "covered_m2",
            "threshold",
            "cores",
            "common",
        )
    }
    summary["comparisons"] = [
        {k: v for k, v in pair.items() if k != "features"} for pair in result["comparisons"]
    ]
    sha = digest(result)
    db.execute(
        """INSERT INTO orbitrisk.municipal_survey(boundary_id,code,sha256,summary,result)
        VALUES(%s,%s,%s,%s,%s) ON CONFLICT(sha256) DO NOTHING""",
        (boundary_id, result["code"], sha, Jsonb(summary), Jsonb(result)),
    )
    return int(
        db.execute("SELECT id FROM orbitrisk.municipal_survey WHERE sha256=%s", (sha,)).fetchone()[
            0
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["pool", "solar_panel"], default="pool")
    parser.add_argument("codes", nargs="+")
    parser.add_argument("--years", type=int, nargs="+", default=[2021, 2024])
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument(
        "--partial",
        action="store_true",
        help="Publish only the shared covered area on tile failures",
    )
    args = parser.parse_args()
    target = args.target
    if args.threshold is None:
        args.threshold = 0.60 if target == "solar_panel" else THRESHOLD
    years = sorted(set(args.years))
    if len(years) < 2 or min(years) < 1900 or max(years) > 2100 or not 0.4 <= args.threshold <= 1:
        parser.error("Choose at least two distinct editions and a threshold from 0.4 to 1")
    with psycopg.connect("", autocommit=True) as db:
        areas = {code: boundary(db, code) for code in args.codes}
        if not args.plan:
            initialize(db)
            if target == "solar_panel":
                from orbitrisk.detection.solar import fit_solar

                model, training = fit_solar()
            else:
                model, training = fit(json.loads(LABELS.read_bytes()))
        for code, (bid, sha, name, geom) in areas.items():
            cores = plan(geom)
            tiles = {xy for c in cores for xy in c.tiles()}
            print(
                code,
                name,
                len(cores),
                "blocks,",
                len(tiles) * len(years),
                "tiles across editions",
                flush=True,
            )
            if args.plan:
                continue
            runs: dict[int, dict[str, Record]] = {}
            for year in years:
                runs[year] = {}
                for i, core in enumerate(cores, 1):
                    try:
                        runs[year][core.key] = scan(core, year, model, training, target)
                    except (OSError, ValueError) as exc:
                        print("Failed", year, core.key, exc, flush=True)
                        if not args.partial:
                            raise
                    print(code, year, i, "/", len(cores), flush=True)
            result = summarize(geom, cores, runs, args.threshold)
            result.update(
                code=code,
                name=name,
                source=SOURCE,
                license="LO-2.0",
                boundary_sha256=sha,
                method=method_for(target),
                training=training,
                version=VERSION,
                sklearn=sklearn.__version__,
                signatures={
                    str(y): {k: r["signature"] for k, r in run.items()} for y, run in runs.items()
                },
            )
            if target != "pool":
                result["target"] = target
            print("Survey", publish(db, bid, result), result["editions"], flush=True)


if __name__ == "__main__":
    main()
