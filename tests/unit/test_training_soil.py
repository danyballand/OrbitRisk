"""Small synthetic lattices for the static SoilGrids departmental summaries."""

import json
import math
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pytest
from shapely.geometry import box

from orbitrisk.catalog import atlas_soil, training_soil

VALUES = {"phh2o": 60, "clay": 201, "sand": 450, "silt": 349, "soc": 312}


@pytest.fixture
def cells(monkeypatch):
    # One sample per degree puts centres at half-integer coordinates.
    monkeypatch.setattr(training_soil, "_PER_DEGREE", 1)
    changes = {}

    def read(url, shape, transform):
        assert shape == (6, 8)
        layer = parse_qs(urlsplit(url).query)["COVERAGEID"][0].removesuffix("_0-5cm_mean")
        values = np.full(shape, VALUES[layer], dtype=np.int16)
        for (x, y), overrides in changes.items():
            col = (x - transform.c) / transform.a
            row = (y - transform.f) / transform.e
            if 0 <= row < shape[0] and 0 <= col < shape[1]:
                values[int(row), int(col)] = overrides.get(layer, VALUES[layer])
        return values, "a" * 64

    monkeypatch.setattr(atlas_soil, "_read", read)
    return changes


def test_pool_centres_across_four_tiles_and_weight_by_latitude(cells):
    # A rectangle astride both seams contains three valid points on two latitudes.
    cells[1.5, 46.5] = {"phh2o": 70}
    cells[2.5, 46.5] = {"soc": 0}
    cells[2.5, 45.5] = {"phh2o": 90}
    result = training_soil.collect({"33": box(1, 45, 3, 47)})
    meta = result["meta"]
    assert meta["depth_cm"] == [0, 5] and meta["units"]["soc"] == "g/kg"
    assert len({r["url"] for r in meta["requests"]}) == 20
    assert {r["sha256"] for r in meta["requests"]} == {"a" * 64}
    [row] = result["records"]
    north, south = (math.cos(math.radians(lat)) for lat in (46.5, 45.5))
    valid = north + 2 * south
    assert row["samples"] == 3
    assert row["coverage"] == pytest.approx(100 * valid / (2 * north + 2 * south))
    assert row["ph"] == pytest.approx((7 * north + 15 * south) / valid)
    assert row["soc"] == 31.2
    assert (row["clay"], row["sand"], row["silt"]) == (20.1, 45, 34.9)
    json.dumps(result, allow_nan=False)


def test_separate_departments_holes_and_empty_or_invalid_centres(cells):
    cells[0.5, 47.5] = {"phh2o": 90}  # Hole, excluded even though the value is valid.
    cells[1.5, 47.5] = {"sand": 350}  # Inconsistent texture invalidates all five properties.
    result = training_soil.collect(
        {
            "2B": box(1, 47, 2, 48),
            "2A": box(-1, 47, 1, 49).difference(box(0.1, 47.1, 0.9, 47.9)),
            "33": box(-1.9, 47, -1.7, 47.2),
        }
    )
    assert len(result["meta"]["requests"]) == 5
    valid, missing, empty = result["records"]
    assert valid["department"] == "2A" and valid["ph"] == 6
    assert valid["samples"] == 3 and valid["coverage"] == 100
    assert missing["department"] == "2B" and missing["coverage"] == 0
    assert empty["coverage"] is None
    for row in (missing, empty):
        assert row["samples"] == 0
        assert all(row[k] is None for k in atlas_soil.LAYERS)
    json.dumps(result, allow_nan=False)


def test_rejects_bad_codes_empty_or_partially_outside_contours():
    for zones in (
        {},
        {"20": box(8, 41, 9, 42)},
        {"67": box(7, 47, 11, 48)},
        {"33": box(0, 45, 0, 45)},
    ):
        with pytest.raises(ValueError, match="Contours"):
            training_soil.collect(zones)
