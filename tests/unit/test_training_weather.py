import json

import numpy as np
import pytest
from pyproj import Geod
from shapely.geometry import Polygon, box

from orbitrisk.catalog import training_weather as weather


def rectangle(left, top, right, bottom):
    """Bounds in native pixel coordinates on a small grid near 50° N."""
    return box(
        left / 30 - 1 / 7200,
        (1500 - bottom) / 30 - 1 / 7200,
        right / 30 - 1 / 7200,
        (1500 - top) / 30 - 1 / 7200,
    )


@pytest.fixture
def climate(monkeypatch):
    for key, value in dict(WEST=0, NORTH=1500, WIDTH=2, HEIGHT=2, COLUMNS=2, ROWS=2).items():
        monkeypatch.setattr(weather, key, value)
    t, y, x = np.indices((204, 4, 4), dtype=np.float32)
    bands = dict(tmin=10 * x, tmax=10 * x + 2, ppt=10 * x + t, **{"def": y}, srad=100 * x)

    def layer(variable, left, top, width, height, start, end, progress):
        assert (start, end, width, height) == (2009, 2025, 2, 2)
        row = 1500 - top
        data = bands[variable][:, row : row + height, left : left + width]
        return data, dict(variable=variable, left=left, top=top)

    monkeypatch.setattr(weather.atlas_weather, "_layer", layer)
    return bands


def test_partial_cells_across_tiles_and_month_order(climate):
    # One cell on the west tile, half a cell to its east and a separate island.
    result = weather.collect({"33": rectangle(1, 0, 2.5, 1), "2A": rectangle(3, 3, 4, 4)})
    rows = result["records"]
    assert len(rows) == 408
    assert rows[0] == dict(
        department="2A", year=2009, month=1, temp=31, rain=30, deficit=3, solar=7.2, coverage=100
    )
    assert rows[204] == dict(
        department="33",
        year=2009,
        month=1,
        temp=14.333333,
        rain=13.333333,
        deficit=0,
        solar=3.2,
        coverage=100,
    )
    assert rows[-1] == dict(rows[204], year=2025, month=12, rain=216.333333)
    meta = result["meta"]
    assert meta["center_offset_degrees"] == dict(lat=-1 / 7200, lon=-1 / 7200)
    assert "TerraClimate" in meta["source"] and "doi.org" in meta["url"]
    assert len(meta["requests"]) == 15
    assert {(q["left"], q["top"]) for q in meta["requests"]} == {(0, 1500), (2, 1500), (2, 1498)}


def test_monthly_common_mask_keeps_zero_and_emits_null_when_missing(climate):
    climate["srad"][0, 0, 2] = np.nan
    climate["ppt"][1, 0, 1] = np.nan
    climate["tmin"][2, 0, 1] = np.nan
    climate["def"][2, 0, 2] = np.inf
    result = weather.collect({"33": rectangle(1, 0, 2.5, 1)})
    json.dumps(result, allow_nan=False)
    a, b, c, d = result["records"][:4]
    assert (a["coverage"], a["rain"], a["temp"], a["deficit"]) == (66.666667, 10, 11, 0)
    assert (b["coverage"], b["rain"], b["solar"]) == (33.333333, 21, 4.8)
    assert c["coverage"] == 0 and all(c[key] is None for key in weather.FIELDS)
    assert d["coverage"] == 100


def test_projected_areas_exclude_holes_and_zero_area_touches(climate):
    north = rectangle(0, 0, 1, 1)
    south = rectangle(0, 1, 1, 2)
    hole = rectangle(0.25, 0.25, 0.75, 0.75)
    zone = north.union(south).difference(hole)
    indices, areas = weather._weights(zone, weather._cells(0, 1500))
    assert indices.tolist() == [0, 2]
    geod = Geod(ellps="WGS84")

    def surface(shape):
        return abs(geod.geometry_area_perimeter(shape)[0])

    np.testing.assert_allclose(areas, [surface(north) - surface(hole), surface(south)], rtol=1e-7)
    assert surface(south) > surface(north)
    assert weather.collect({"01": zone})["records"][0]["deficit"] == pytest.approx(
        areas[1] / areas.sum(), abs=1e-6
    )


@pytest.mark.parametrize("zones", [{}, {"01": Polygon()}, {"01": rectangle(0, 0, 4.1, 4)}])
def test_invalid_or_uncovered_department_rejected_before_download(zones, climate, monkeypatch):
    monkeypatch.setattr(weather.atlas_weather, "grid", lambda *_: pytest.fail("network"))
    with pytest.raises(ValueError, match="Contour départemental"):
        weather.collect(zones)


def test_soil_stock_is_an_independent_area_weighted_layer(climate):
    climate["soil"] = climate["ppt"].copy()
    # Rain and solar coverage are irrelevant for the independently observed stock.
    climate["srad"][:, :, :] = np.nan
    climate["soil"][1, :, 1] = np.nan
    zone = rectangle(1, 0, 2.5, 1)
    result = weather.collect({"33": zone}, soil_only=True)
    records = result["records"]
    assert records[0]["soil_mm"] == pytest.approx((10 + 20 / 2) / 1.5)
    assert records[1]["soil_mm"] == 21
    assert records[1]["coverage"] == pytest.approx(100 / 3)
    assert result["meta"]["units"]["soil_mm"] == "mm"
    assert all(r["variable"] == "soil" for r in result["meta"]["requests"])
