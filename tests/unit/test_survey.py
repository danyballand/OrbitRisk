"""Municipal aggregation independent of IGN and the pilot database."""

import pytest
from shapely.geometry import box, mapping
from shapely.ops import transform

pytest.importorskip("sklearn")
pytest.importorskip("psycopg")
from orbitrisk.detection.grid import Core, plan  # noqa: E402
from orbitrisk.detection.survey import gps, summarize  # noqa: E402

LEFT = Core(261182, 188928, 6, 6)
RIGHT = Core(261188, 188928, 6, 6)
AREA = LEFT.extent().union(RIGHT.extent()).buffer(-1)


def candidate(offset):
    x = LEFT.extent().bounds[2] + offset
    y = LEFT.extent().centroid.y
    return dict(
        geometry=mapping(transform(gps, box(x - 2, y - 2, x + 2, y + 2))),
        properties={"class": "pool", "edge": False, "score": 0.9},
    )


def test_padded_cores_and_cross_seam_track():
    assert plan(AREA) == [LEFT, RIGHT]
    assert set(LEFT.tiles()) & set(RIGHT.tiles())
    assert not LEFT.owns([7 * 256 - 4, 350, 8, 10])
    assert RIGHT.owns([252, 350, 8, 10])
    empty = {"features": []}
    runs = {
        2021: {LEFT.key: {"features": [candidate(-1), candidate(-600)]}, RIGHT.key: empty},
        2024: {LEFT.key: empty, RIGHT.key: {"features": [candidate(1)]}},
        2025: {LEFT.key: empty, RIGHT.key: empty},
    }
    out = summarize(AREA, [LEFT, RIGHT], runs, 0.75)
    assert [r["count"] for r in out["editions"]] == [1, 1, 0]
    assert len(out["comparisons"]) == 3
    assert out["comparisons"][0]["counts"]["persistent"] == 1
    assert out["comparisons"][1]["counts"]["disappeared"] == 1


def test_partial_only_uses_common_ground():
    runs = {
        2021: {LEFT.key: {"features": []}, RIGHT.key: {"features": [candidate(22)]}},
        2024: {LEFT.key: {"features": []}},
    }
    out = summarize(AREA, [LEFT, RIGHT], runs, 0.75)
    assert out["common"] == 1
    assert out["covered_m2"] < out["area_m2"]
    assert out["editions"][1]["missing"] == [RIGHT.key]
    assert out["editions"][0]["count"] == 0
    assert not out["comparisons"][0]["features"]
    runs[2024].clear()
    with pytest.raises(ValueError, match="No common"):
        summarize(AREA, [LEFT, RIGHT], runs, 0.75)
