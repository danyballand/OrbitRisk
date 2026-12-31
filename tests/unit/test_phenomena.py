"""Common-period measurements and visual review binding."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from shapely.geometry import box
from shapely.ops import transform

from orbitrisk.api.phenomena import solar_review
from orbitrisk.detection import cover_change as cover


def test_common_grid_excludes_intermediate_clouds_and_missing_edges(monkeypatch, tmp_path):
    monkeypatch.setattr(cover, "ROOT", tmp_path)
    for year, values in enumerate(
        [[1, 1, 1, 2, 7, 0], [1, 10, 1, 2, 7, 1], [2, 1, 1, 1, 1, 1]], 2017
    ):
        path = tmp_path / f"{year}.tif"
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            height=2,
            width=3,
            dtype="uint8",
            count=1,
            crs=32630,
            transform=cover.GRID,
            nodata=0,
        ) as dst:
            dst.write(np.array(values, dtype=np.uint8).reshape((2, 3)), 1)
        path.with_suffix(".json").write_text(
            json.dumps({"year": year, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        )
    zone = transform(
        Transformer.from_crs(32630, 4326, always_xy=True).transform,
        box(637001, 5049981, 637029, 5049999),
    )
    out = cover.measure(zone, "water", 2017, 2019)
    meta = out["metadata"]
    assert meta["compared_m2"] == 400 and meta["excluded_m2"] == 200
    assert [s["value"] for s in meta["series"]] == [200, 200, 300]
    assert meta["gain"] == 200 and meta["loss"] == 100
    assert {f["properties"]["kind"] for f in out["features"]} == {"gain", "loss", "excluded"}
    assert cover.measure(zone, "built", 2017, 2019)["metadata"]["loss"] == 100
    assert cover.measure(zone, "trees", 2017, 2019)["metadata"]["gain"] == 100
    with pytest.raises(ValueError):
        cover.measure(zone, "water", 2017, 2020)
    with pytest.raises(ValueError):
        cover.measure(box(0, 0, 0.001, 0.001), "water", 2017, 2019)

    path.with_suffix(".json").write_text("{}")
    with pytest.raises(ValueError, match="fingerprint"):
        cover.measure(zone, "water", 2017, 2019)


def test_solar_review_never_crosses_survey_versions():
    reviews = json.loads(Path("examples/solar_reviews/33402.json").read_text())
    pair = {
        "start": 2021,
        "end": 2024,
        "features": [dict(id=key, properties={}) for key in reviews["labels"]],
        "counts": {},
    }
    row = {"result": {"code": "33402"}, "sha256": "mismatch"}
    assert not solar_review(row, pair)
    row["sha256"] = reviews["sha256"]
    result = solar_review(row, pair)
    assert result["gain"] == 1 and result["loss"] == 0
    assert result["counts"]["rejected"] == 11
    pair["features"].pop()
    assert not solar_review(row, pair)
