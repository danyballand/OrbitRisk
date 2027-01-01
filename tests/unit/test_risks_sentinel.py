"""Verify the image evidence independently of the weather and harvest cohorts."""

from collections import Counter
from datetime import date

import numpy as np
import pytest
from rasterio.io import MemoryFile

from orbitrisk.catalog import risks_sentinel as satellite


@pytest.fixture(scope="module")
def table():
    return satellite.load()


def test_mask_coverage_and_original_indices():
    grid = np.full((2, 10, 10), 254, dtype="uint8")
    grid[0, :6] = 135
    grid[1, :6] = 84
    row = dict(status="ok", valid_pixels=60, pixels=100, coverage_pct=60, ndvi=0.354, ndmi=-0.16)
    assert satellite._usable(row, 100, grid)
    with pytest.raises(ValueError, match="Indice"):
        satellite._usable(row | dict(ndmi=0.16), 100, grid)
    with pytest.raises(ValueError, match="Couverture"):
        satellite._usable(row | dict(valid_pixels=59, coverage_pct=59), 100, grid)
    with pytest.raises(ValueError, match="Couverture"):
        satellite._usable(row | dict(valid_pixels=24, pixels=40), 40, grid)


def test_filter_before_averaging_even_for_old_vintages():
    first = dict(
        key="pixels/a",
        date="2021-03-01",
        available="2023-04-30",
        position=0,
        valid_pixels=1000,
        ndvi=0.5,
        ndmi=-0.4,
    )
    second = first | dict(key="pixels/b", position=1, valid_pixels=25, ndvi=0.1)
    last = first | dict(key="pixels/c", date="2021-03-16", valid_pixels=50, ndvi=0.9, ndmi=0.2)
    late = last | dict(key="pixels/d", available="2023-05-01", position=1, valid_pixels=200)
    extra = last | dict(key="extra/e", date="2021-03-31")
    rows = {("33", 2021, 3): [extra, first, second, last, late]}
    assert satellite.project(rows, "33", 2021, 5, date(2021, 5, 1), True) is None
    dated = satellite.project(rows, "33", 2021, 5, date(2023, 5, 1), True)
    assert dated["x"] == pytest.approx(dict(s2_ndvi=0.6, s2_ndmi=-0.1))
    assert dated["shots"] == [first, second, last]
    assert dated["preview"] == last
    assert dated["windows"] == 2 and dated["dates"] == ["2021-03-01", "2021-03-16"]
    assert dated["available"] == "2023-04-30"
    future = satellite.project(rows, "33", 2021, 5, date(2024, 5, 1), True)
    assert future["preview"] == late and extra not in future["shots"]
    after = satellite.project(rows, "33", 2021, 5, date(2021, 5, 1), False)
    assert after["preview"] == extra and late in after["shots"]
    assert satellite.project(rows, "33", 2021, 6, date(2024, 6, 1), False) is None
    with pytest.raises(ValueError):
        satellite.project(rows, "33", 2021, 5, date(2020, 5, 1), True)


def test_pinned_footprints_and_dates(table):
    shots = [s for rows in table.values() for s in rows]
    assert Counter(s["key"].split("/")[0] for s in shots) == {"pixels": 1154, "extra": 356}
    assert len({(s["mask_key"], s["date"]) for s in shots}) == len(shots)
    assert all(s["valid_pixels"] >= max(25, 0.6 * s["pixels"]) for s in shots)
    for code, year, month in table:
        cutoff = date(year, month + 2, 1)
        view = satellite.project(table, code, year, month + 2, cutoff, True)
        if view:
            assert view["mask_year"] == year - 2
            assert view["available"] < cutoff.isoformat()
            for s in view["shots"]:
                assert s["key"].startswith("pixels/") and s["month"] == month
                assert s["date"] <= s["available"] <= view["available"]
                assert "fixed" not in s


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")
@pytest.mark.parametrize("year,dated,prefix", [(2021, False, "extra/"), (2024, True, "pixels/")])
def test_render_last_visible_window_from_both_sources(table, year, dated, prefix):
    view = satellite.project(table, "33", year, 5, date(year, 5, 1), dated)
    preview = view["preview"]
    assert preview["key"].startswith(prefix)
    assert preview["date"] == view["dates"][-1]
    assert preview in view["shots"]
    with MemoryFile(satellite.image(preview, "ndvi")) as mem, mem.open() as src:
        assert src.read().shape == (4, 128, 128)
        assert np.count_nonzero(src.read(4)) == preview["pixels"]
    with pytest.raises(ValueError):
        satellite.image(preview | dict(sha256="0" * 64), "ndmi")
