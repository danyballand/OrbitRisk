import pytest
from shapely.geometry import box, mapping

from orbitrisk.detection.tracking import compare


def run(year, *positions):
    meta = dict(
        year=year,
        block="a",
        width=512,
        height=512,
        training="a",
        method="v1",
        sklearn="1",
        footprint=mapping(box(-0.001, -0.001, 0.001, 0.001)),
    )
    features = []
    for x, score in positions:
        lon = x / 111320
        features.append(
            dict(
                geometry=mapping(box(lon - 0.00001, -0.00001, lon + 0.00001, 0.00001)),
                properties=dict(block="a", score=score, edge=False, **{"class": "pool"}),
            )
        )
    return dict(scenes=[meta], features=features)


def test_one_case_per_component():
    a = run(2021, (0, 0.9), (20, 0.8), (40, 0.9), (80, 0.65))
    b = run(2024, (1, 0.9), (21, 0.9), (19, 0.9), (60, 0.9))
    r = compare(a, b, 0.75)
    assert r["counts"] == dict(persistent=1, uncertain=1, appeared=1, disappeared=1)
    group = r["features"][1]["properties"]
    assert group["reasons"] == ["multiple"]
    assert len(group["after"]) == 2
    assert len(group["before"]) == 1
    assert not compare(a, b, 1)["features"]


@pytest.mark.parametrize(
    "x,score,reason", [(5, 0.9, "offset"), (1, 0.5, "weak"), (107, 0.9, "edge")]
)
def test_caution(x, score, reason):
    a = run(2021, (106 if x == 107 else 0, 0.9))
    r = compare(a, run(2024, (x, score)), 0.75)
    assert r["counts"] == {"uncertain": 1}
    assert r["features"][0]["properties"]["reasons"] == [reason]


def test_coverage_and_time():
    a = run(2021, (10, 0.9))
    b = run(2024)
    for older, newer in [(a, a), (b, a)]:
        with pytest.raises(ValueError):
            compare(older, newer, 0.75)
    a["scenes"].append({**a["scenes"][0], "block": "other"})
    assert compare(a, b, 0.75)["excluded"] == ["other"]
    b["scenes"][0]["training"] = "different"
    with pytest.raises(ValueError):
        compare(a, b, 0.75)
