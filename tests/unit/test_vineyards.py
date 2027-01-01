"""Synthetic contamination of satellite dates and the counterfactual mask."""

import json
from datetime import date
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import vineyards
from orbitrisk.timeseries import vineyards as model


@pytest.fixture
def gironde():
    with ZipFile(vineyards.SNAPSHOT) as z:
        return json.loads(z.read("observations.json"))["33-2025"]


@pytest.mark.parametrize("day", [None, "2025-07-01", "2025-07-02"])
def test_ineligible_may_suppresses_slope_and_pixels(gironde, day):
    for shot in gironde["months"][-1]["shots"]:
        shot["available"] = day
        shot["zone"]["ndvi"] = 99
        shot["vineyard"]["ndmi"] = 99
    view = model.project(gironde, date(2025, 7, 1))
    assert "mai" in model._missing(view)
    for k in model.SCOPES:
        assert view[k]["ndvi_slope"] is view[k]["ndmi_slope"] is None
        assert view["months"][-1][k]["ndvi"] is None
        for shot in view["months"][-1]["shots"]:
            assert not shot["visible"] and not shot["paired"] and not shot["key"]
            assert all(v is None for v in shot[k].values())


def test_same_dates_for_means_in_both_footprints(gironde):
    may = gironde["months"][-1]["shots"]
    may[0]["vineyard"].update(status="cloudy", ndvi=None, ndmi=None)
    may[0]["zone"]["ndvi"] = 0.99
    result = model.project(gironde, date(2025, 7, 1))
    assert not model._missing(result)
    month = result["months"][-1]
    assert month["count"] == 1
    for k in model.SCOPES:
        assert month[k]["ndvi"] == may[1][k]["ndvi"]
    assert month["shots"][0]["visible"] and not month["shots"][0]["paired"]
    may[1]["date"] = "2025-04-29"
    with pytest.raises(ValueError, match="quinzaine"):
        model.project(gironde, date(2025, 7, 1))
