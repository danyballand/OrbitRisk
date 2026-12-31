"""Train on separate image blocks, score dated scenes, publish reviewable candidates."""

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import psycopg
import rasterio
import sklearn
from psycopg.types.json import Jsonb
from pydantic import HttpUrl
from pyproj import Transformer
from rasterio.io import MemoryFile
from sklearn.ensemble import ExtraTreesClassifier

from orbitrisk.catalog.ingest import Manifest, Row, initialize, save
from orbitrisk.detection.imagery import BLOCKS, ORIGIN, PITCH, ROOT, SIZE, fetch
from orbitrisk.detection.model import (
    METHOD,
    THRESHOLD,
    Image,
    evaluate,
    method_for,
    predict,
    samples,
    train,
)

LABELS = Path("examples/pool_centers.json")
SOURCE = "https://www.data.gouv.fr/datasets/bd-ortho-r"
TO_GPS = Transformer.from_crs(3857, 4326, always_xy=True)


@dataclass
class Scene:
    metadata: dict[str, Any]
    preview: bytes
    rows: list[Row]


def read(path: Path, expected: str | None = None) -> tuple[Image, Any, str]:
    with rasterio.open(path) as src:
        t = src.transform
        if (
            src.driver != "GTiff"
            or src.crs != "EPSG:3857"
            or src.dtypes != ("uint8",) * 3
            or t.b
            or t.d
            or t.e != -t.a
            or t.a <= 0
            or not 64 <= src.width <= 2048
            or not 64 <= src.height <= 2048
            or src.width % 2
            or src.height % 2
        ):
            raise ValueError(f"Expected north-up RGB byte GeoTIFF in EPSG:3857: {path}")
        if not src.dataset_mask().all():
            raise ValueError("Partial coverage")
        rgb = src.read()
        digest = hashlib.sha256(rgb.tobytes()).hexdigest()
        if expected and (digest != expected or src.width != SIZE * 256 or src.height != SIZE * 256):
            raise ValueError(f"RGB pixels do not match annotations: {path}")
        return rgb, t, digest


def source(labels: dict[str, Any], year: int, block: str) -> tuple[Image, Any, str]:
    key = f"{year}/{block}"
    path = ROOT / str(year) / f"{block}.tif"
    if not path.is_file():
        fetch(year, block)
    rgb, t, digest = read(path, labels["rgb_sha256"][key])
    x, y = BLOCKS[block]
    if not (
        math.isclose(t.c, x * 256 * PITCH - ORIGIN, abs_tol=1e-6)
        and math.isclose(t.f, ORIGIN - y * 256 * PITCH, abs_tol=1e-6)
        and math.isclose(t.a, PITCH)
    ):
        raise ValueError("Unexpected pilot georeferencing")
    return rgb, t, digest


def fit(labels: dict[str, Any]) -> tuple[ExtraTreesClassifier, str]:
    batches = []
    digest = hashlib.sha256(METHOD.encode())
    for block, centers in labels["train"].items():
        rgb, _, fingerprint = source(labels, 2024, block)
        digest.update(json.dumps([block, centers, fingerprint]).encode())
        batches.append(samples(rgb, centers))
    return train(batches), digest.hexdigest()


def bounds(t: Any, left: float, top: float, right: float, bottom: float) -> dict[str, Any]:
    x1, y1 = t * (left, top)
    x2, y2 = t * (right, bottom)
    west, north = TO_GPS.transform(x1, y1, errcheck=True)
    east, south = TO_GPS.transform(x2, y2, errcheck=True)
    return {
        "type": "Polygon",
        "coordinates": [
            [[west, north], [west, south], [east, south], [east, north], [west, north]]
        ],
    }


def detect(
    model: ExtraTreesClassifier,
    training: str,
    year: int,
    block: str,
    image: tuple[Image, Any, str],
    reference: list[list[int]] | None = None,
    *,
    include_preview: bool = True,
    target: str = "pool",
) -> Scene:
    rgb, t, fingerprint = image
    _, height, width = rgb.shape
    footprint = bounds(t, 0, 0, width, height)
    latitude = footprint["coordinates"][0][0][1]
    pitch = t.a * math.cos(math.radians(latitude))
    detections = predict(model, rgb, pitch)
    metadata = {
        "year": year,
        "block": block,
        "rgb_sha256": fingerprint,
        "training": training,
        "method": method_for(target),
        "sklearn": sklearn.__version__,
        "threshold": THRESHOLD,
        "width": width,
        "height": height,
        "footprint": footprint,
        "evaluation": evaluate(detections, reference, pitch) if reference is not None else None,
    }
    rows: list[Row] = []
    for i, d in enumerate(detections, 1):
        left, top = d.x - d.width / 2, d.y - d.height / 2
        props = {
            "name": f"{block}-{i}",
            "class": target,
            "status": "candidate",
            "block": block,
            "year": year,
            "score": d.score,
            "method": method_for(target),
            "rgb_sha256": fingerprint,
            "box": [left, top, d.width, d.height],
            "edge": min(left, top, width - left - d.width, height - top - d.height) < 5,
        }
        rows.append((None, None, props, bounds(t, left, top, left + d.width, top + d.height)))
    if not include_preview:
        return Scene(metadata, b"", rows)
    with MemoryFile() as mem:
        with mem.open(driver="PNG", width=width, height=height, count=3, dtype="uint8") as out:
            out.write(rgb)
        preview = mem.read()
    return Scene(metadata, preview, rows)


def publish(db: psycopg.Connection[Any], year: int, scenes: list[Scene]) -> str:
    if len({s.metadata["block"] for s in scenes}) != len(scenes):
        raise ValueError("Duplicate scene")
    if not scenes or any(s.metadata["year"] != year for s in scenes):
        raise ValueError("Missing or inconsistent scene year")
    spec = Manifest(
        topic="pool_candidates",
        title=f"Piscines candidates · Mérignac {year}",
        unit=None,
        source="IGN BD ORTHO · OrbitRisk",
        source_url=HttpUrl(SOURCE),
        license="LO-2.0",
        territory="33281",
        kind="vector",
        start_date=date(year, 1, 1),
        end_date=date(year, 12, 31),
        files=[s.metadata["block"] for s in scenes],
    )
    rows = [row for scene in scenes for row in scene.rows]
    digest = hashlib.sha256(
        json.dumps([[s.metadata for s in scenes], rows], sort_keys=True).encode()
    )
    with db.transaction():
        initialize(db)
        key = save(db, spec, rows, digest.hexdigest(), allow_empty=True)
        for s in scenes:
            db.execute(
                """INSERT INTO orbitrisk.detection_scene VALUES (%s,%s,%s,%s)
                 ON CONFLICT DO NOTHING""",
                (int(key.split("-")[1]), s.metadata["block"], Jsonb(s.metadata), s.preview),
            )
    return key


def run() -> None:
    labels = json.loads(LABELS.read_bytes())
    model, training = fit(labels)
    batches = []
    for year, blocks in labels["evaluation"].items():
        if blocks.keys() & labels["train"].keys():
            raise ValueError("Test scenes must be separate from training")
        scenes = []
        for block, centers in blocks.items():
            scene = detect(
                model, training, int(year), block, source(labels, int(year), block), centers
            )
            print(year, block, scene.metadata["evaluation"], flush=True)
            scenes.append(scene)
        batches.append((int(year), scenes))
    with psycopg.connect("") as db:
        keys = [publish(db, year, scenes) for year, scenes in batches]
    print("Published", *keys)


if __name__ == "__main__":
    run()
