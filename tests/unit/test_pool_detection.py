"""Offline geometry, calibration and separation checks for the aerial pilot."""

import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

pytest.importorskip("sklearn")
pytest.importorskip("psycopg")
from orbitrisk.detection.imagery import BLOCKS, SIZE  # noqa: E402
from orbitrisk.detection.model import Detection, evaluate, objects, predict, samples, train  # noqa: E402
from orbitrisk.detection.pipeline import detect, read  # noqa: E402


def test_disjoint_ground_and_dates():
    labels = json.loads(Path("examples/pool_centers.json").read_bytes())

    def extent(block):
        x, y = BLOCKS[block]
        return box(x, y, x + SIZE, y + SIZE)

    panels = labels["evaluation"]
    assert panels["2021"].keys() == panels["2024"].keys()
    for block in panels["2024"]:
        for other in set(BLOCKS) - {block}:
            assert extent(block).intersection(extent(other)).area == 0
        assert block not in labels["train"]


def test_matching_uses_distance_gate_and_one_to_one():
    predictions = [
        Detection(30, 30, 20, 20, 0.8, 100),
        Detection(32, 32, 20, 20, 0.85, 100),
        Detection(120, 120, 20, 20, 0.6, 100),
    ]
    assert evaluate(predictions, [[20, 20], [80, 80]], 0.21) == dict(
        predicted=2, matched=1, reference=2
    )
    assert evaluate([], [[20, 20]], 0.21)["matched"] == 0
    assert evaluate(predictions, [[80, 80]], 0.21)["matched"] == 0


def test_component_sizes_and_non_pool_shapes():
    image = np.zeros((100, 100), dtype=np.float32)
    image[4:11, 4:15] = 0.9
    image[30:32, 30:32] = 0.95
    image[50:90, 50:90] = 0.95
    items = objects(image, 0.21)
    assert len(items) == 1 and items[0].score == 0.9


def test_learning_and_georeferencing(tmp_path):
    image = np.full((3, 160, 160), 45, dtype=np.uint8)
    image[:, 70:90, 60:100] = np.array([60, 210, 220])[:, None, None]
    estimator = train([samples(image, [[512, 512]])])
    with pytest.raises(ValueError, match="21 cm"):
        predict(estimator, image, 1)
    path = tmp_path / "test.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=160,
        width=160,
        count=3,
        crs="EPSG:3857",
        transform=from_origin(-70000, 5600000, 0.30, 0.30),
        dtype="uint8",
    ) as out:
        out.write(image)
    with pytest.raises(ValueError, match="annotations"):
        read(path, "wrong")
    scene = detect(estimator, "test", 2024, "sample", read(path))
    assert scene.preview.startswith(b"\x89PNG")
    assert len(scene.rows) == 1
    _, _, props, geom = scene.rows[0]
    assert props["status"] == "candidate" and props["score"] > 0.75
    lon, lat = geom["coordinates"][0][0]
    assert -1 < lon < 0 and 44 < lat < 46
