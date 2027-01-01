"""Audit the added Sentinel-2 dates against their original 20 m grids and editions."""

import json
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import frost_extra, frost_extra_build, wine_calendar


@pytest.fixture(scope="module")
def gironde():
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        return json.loads(z.read("observations.json"))["33-2021"]["windows"]


def test_pinned_inventory_has_unique_new_dates_and_complete_sources():
    frost_extra.verify()
    data = frost_extra.report()
    shots = [s for row in data["windows"].values() for s in row["shots"]]
    clear = [s for s in shots if s["status"] == "ok"]
    assert {s["scene_id"] for s in shots} == set(data["items"])
    with ZipFile(frost_extra.SNAPSHOT) as z:
        assert {s["key"] for s in shots} == set(z.namelist()) - {"report.json"}
    assert (len(data["schedule"]), len(shots), len(clear), len(data["items"])) == (
        205,
        478,
        356,
        172,
    )
    assert len(data["windows"]) == 187
    assert len({k[:7] for k in data["windows"]}) == 80
    assert data["summary"] == {
        "clear": len(clear),
        "departments": 10,
        "scenes": len(data["items"]),
        "seasons": len({k[:7] for k in data["windows"]}),
        "shots": len(shots),
        "timely": sum(s["available"] < s["date"][:4] + "-08-01" for s in clear),
        "windows": len(data["windows"]),
    }


def test_clear_day_can_be_cloudy_only_in_one_window(gironde):
    for window in gironde:
        additions, grids = frost_extra.read("33", 2021, window)
        assert not {s["date"] for s in window["shots"]} & {s["date"] for s in additions}
        by_date = {s["date"]: s for s in additions}
        assert {"2021-04-05", "2021-04-08", "2021-04-15"} <= by_date.keys()
        eighth = by_date["2021-04-08"]
        assert eighth["available"] == "2022-11-06"
        assert eighth["status"] == ("cloudy" if window["position"] == 0 else "ok")
        for s in additions:
            assert s["transform"] == window["transform"]
            for layer, key in zip(grids[s["key"]], ("ndvi", "ndmi"), strict=True):
                valid = layer <= 200
                assert valid.sum() == s["valid_pixels"]
                if s["status"] == "ok":
                    # Stored grid cells are rounded to 0.01, unlike the scene mean.
                    assert s[key] == pytest.approx(layer[valid].mean() / 100 - 1, abs=0.005001)
                else:
                    assert s[key] is None


def test_duplicate_acquisition_and_shifted_window_are_rejected(gironde):
    base = gironde[0]
    with pytest.raises(ValueError, match="dupliquée"):
        frost_extra.read("33", 2021, base | dict(shots=[{"date": "2021-04-05"}]))
    with pytest.raises(ValueError, match="grille"):
        frost_extra.read("33", 2021, base | dict(transform=[20, 0, 0, 0, -20, 0]))


def test_edition_checks_all_four_cogs_and_stac():
    key, source = next(iter(frost_extra.report()["items"].items()))
    with pytest.raises(ValueError, match="bandes"):
        frost_extra._validate(key, source | dict(assets={}))
    with pytest.raises(ValueError, match="édition"):
        frost_extra._validate(key, source | dict(available="2001-01-01"))
    later = source["assets"]["nir"] | dict(last_modified="Tue, 01 Jan 2030 00:00:00 GMT")
    with pytest.raises(ValueError, match="édition"):
        frost_extra._validate(key, source | dict(assets=source["assets"] | dict(nir=later)))


def test_sampling_plan_uses_cloud_cover_and_frost_gaps_only():
    item = dict(
        properties={
            "datetime": "2023-03-17T10:00:00Z",
            "updated": "2023-03-19T10:00:00Z",
            "eo:cloud_cover": 40,
        }
    )
    event = dict(start="2023-04-07", end="2023-04-07", pairs=[dict(timely=False)])
    select = frost_extra_build.selected
    assert select(1, False, item, [])
    assert not select(2, False, item, [])
    assert select(2, False, item, [event])
    assert not select(2, False, item, [event | dict(pairs=[dict(timely=True)])])
    item["properties"]["updated"] = "2023-08-01T00:00:00Z"
    assert not select(2, False, item, [event])
    item["properties"]["eo:cloud_cover"] = 35
    assert select(2, False, item, [event | dict(pairs=[])])
    item["properties"]["datetime"] = "2023-03-16T10:00:00Z"
    assert not select(2, False, item, [event | dict(pairs=[])])
    item["properties"]["eo:cloud_cover"] = 5
    assert select(2, False, item, [])


def test_wrong_grid_in_raw_reflectances_is_rejected():
    with pytest.raises(ValueError, match="dimensions"):
        frost_extra_build._calibrate({"1-red": np.zeros((128, 128), dtype=np.uint16)}, {}, 1)
