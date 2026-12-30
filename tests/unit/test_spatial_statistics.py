"""Independent checks for spatial comparisons and sparse monitoring networks."""

from datetime import date

import pytest
from shapely.geometry import Point, box, mapping

from orbitrisk.timeseries.spatial import Site, association, compare, histories


def point(x, delta):
    return Site(str(x), str(x), mapping(Point(x, 1)), [0, delta])


def test_common_panel_zero_missing_ties_and_movement():
    moved = point(3, 50)
    moved.moved = True
    report = compare([point(1, 0), point(2, None), moved, point(4, 0), point(5, -3)], 1)
    assert report["summary"]["used"] == 3
    assert report["summary"]["delta"] == -1
    assert [f["properties"]["rank"] for f in report["features"]] == [1, None, None, 1, 3]
    assert report["limits"] is None


def test_overlapping_zones_and_custom_selection():
    sites = [point(i, i) for i in range(1, 6)]
    zones = [
        dict(name=str(i), code=str(i), geometry=mapping(box(i, 0, i + 2, 2))) for i in (0, 2, 7)
    ]
    r = compare(sites, 1, zones)
    assert r["ambiguous"] == 1 and r["outside"] == 1
    assert [f["properties"]["delta"] for f in r["features"]] == [1, 3.5, None]
    r = compare(sites, 1, zones, area=box(0, 0, 1.5, 2))
    assert r["summary"]["used"] == 1 and len(r["features"]) == 1
    assert compare(sites, 1, area=box(-3, -3, -1, -1))["summary"]["delta"] is None


def test_robust_flags_and_matched_correlation():
    sites = [point(x, x) for x in range(7)] + [point(7, 100)]
    assert [r["properties"]["unusual"] for r in compare(sites, 1)["features"]] == [False] * 7 + [
        True
    ]
    assert compare([point(i, 1) for i in range(9)], 1)["limits"] is None
    other = [point(i, -i) for i in range(6)]
    other[0].geometry = mapping(Point(20, 30))
    other[1].values[1] = None
    r = association(sites, other, 1)
    assert r["r"] == pytest.approx(-1)
    assert len(r["pairs"]) == 4
    assert association(sites, other[:4], 1)["r"] is None
    assert association(sites, [point(i, 3) for i in range(7)], 1)["r"] is None


def test_histories_check_leap_days_and_fixed_location():
    rows = [
        dict(
            code="a",
            geometry=mapping(Point(1, 1)),
            properties={"field": "RR"},
            observed_on=date(y, m, 1),
            value=2,
        )
        for y in range(2019, 2021)
        for m in range(1, 13)
    ]
    years = range(2019, 2021)
    assert histories(rows[:-1], years, False)[0].values == [24, None]
    rows[0]["geometry"] = mapping(Point(2, 1))
    assert not histories(rows, years, False)[0].complete
    with pytest.raises(ValueError, match="Duplicate"):
        histories(rows + rows, years, False)
    daily = [
        dict(
            code="b",
            properties={},
            geometry=mapping(Point(1, 2)),
            value=1,
            observed_on=date.fromordinal(date(2020, 1, 1).toordinal() + i),
        )
        for i in range(366)
    ]
    assert histories(daily[:-1], years, False)[0].values == [None, None]
    assert histories(daily, years, False)[0].values == [None, 1]
