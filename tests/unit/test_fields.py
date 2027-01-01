"""Co-registration and shared observation support in the expanded field study."""

from io import BytesIO
from typing import get_args
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import (
    fields,
    fields_build,
    harvest,
    season_build,
    season_collect,
    season_metrics,
)
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.timeseries import fields as model


def test_grids_extend_existing_sites_without_moving_them():
    original = season_collect.grids()
    expanded = season_collect.grids(fields=True)
    assert len(original) == 23 * 8
    assert set(expanded) == {(c, y) for c in SITES for y in YEARS}
    assert all(original[k] == expanded[k] for k in original)


def test_crop_and_zone_must_have_good_data_on_the_same_day():
    ok = dict(status="ok", ndvi=0.25, ndmi=0.04)
    obscured = dict(status="cloudy", ndvi=None, ndmi=None)
    shots = [
        dict(half=1, paired=False, zone=ok, crop=obscured),
        dict(half=2, paired=False, zone=obscured, crop=ok),
    ]
    result = model.paired_month(shots)
    assert result["count"] == 0 and result["zone"]["ndvi"] is result["crop"]["ndvi"] is None
    shots[0].update(paired=True)
    with pytest.raises(ValueError):
        model.paired_month(shots)
    shots[0].update(crop=dict(ok, ndvi=0.75))
    one = model.paired_month(shots)
    assert one["count"] == 1 and one["zone"] == ok_indices(ok) and one["crop"]["ndvi"] == 0.75
    shots[1].update(paired=True, zone=dict(ok, ndmi=0.24))
    pair = model.paired_month(shots)
    assert pair["count"] == 2 and pair["zone"]["ndmi"] == 0.14 and pair["crop"]["ndvi"] == 0.5
    with pytest.raises(ValueError):
        model.paired_month([shots[0], shots[0]])


def ok_indices(observation):
    return {k: observation[k] for k in ("ndvi", "ndmi")}


def test_one_raster_supplies_multiple_masks_before_display_quantization(monkeypatch, tmp_path):
    size = season_metrics.SIDE
    red = np.ones((2 * size, 2 * size))
    nir = red.copy()
    nir[:, :size] = 2
    scl = np.full_like(red, 4)
    scl[0, 0] = 9
    bands = dict(red=red, nir=nir, scl=scl, swir16=red)
    meta = dict(source={"url": "example"}, date="2020-05-01")
    monkeypatch.setattr(season_build, "read_bands", lambda *args: (meta, bands))
    mask = np.zeros((size, size), dtype=bool)
    mask[:, : size // 2] = True
    images = {}
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        measured = fields_build._measure(
            archive,
            tmp_path,
            dict(image_key="28-2020"),
            {"wheat": mask, "maize": ~mask},
            5,
            1,
            dict(id="scene"),
            images,
        )
        assert len(archive.namelist()) == len(images) == 1
    a, b = measured["wheat"], measured["maize"]
    assert a["paired"] and b["paired"] and a["key"] == b["key"] and a["zone"] == b["zone"]
    assert a["crop"]["valid_pixels"] == size * size // 2 - 1
    assert a["zone"]["valid_pixels"] == size * size - 1
    assert a["crop"]["ndvi"] == 0.333333 and b["crop"]["ndvi"] == 0
    with ZipFile(out) as source:
        grid = fields._grid(source, a)
        assert grid[0, 0, 0] == 254 and grid[0, 0, 1] == 133


def test_expanded_snapshot_contains_every_window_and_dates_are_shared():
    days = {}
    for crop in get_args(harvest.Crop):
        report = fields.report(crop)
        for site in report["sites"]:
            assert [r["year"] for r in site["seasons"]] == list(YEARS)
            for s in site["seasons"]:
                assert [m["month"] for m in s["months"]] == list(model.MONTHS)
                for m in s["months"]:
                    assert model.paired_month(m["shots"]) == {
                        k: m[k] for k in ("zone", "crop", "count")
                    }
                    for shot in m["shots"]:
                        assert shot["crop"]["pixels"] == s["pixels"]
                        key = (site["code"], s["year"], m["month"], shot["half"])
                        common = (shot["scene_id"], shot["date"], shot["sha256"], shot["zone"])
                        assert days.setdefault(key, common) == common
    assert len(days) == len(SITES) * len(YEARS) * 4 * 2
