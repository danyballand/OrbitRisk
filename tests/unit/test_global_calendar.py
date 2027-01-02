"""Calendar and area controls without network access or local source files."""

import gzip
import io

import numpy as np
import pytest
from scipy.io import netcdf_file

from orbitrisk.catalog import global_calendar as calendar


def _synthetic(tmp_path, monkeypatch, *, unit=b"km^2", shift=0.0, duration=0.0):
    """One native 6×6 block with four usable samples and no interpolated dates."""
    monkeypatch.setattr(calendar, "SHAPE", (6, 6))
    buffer = io.BytesIO()
    with netcdf_file(buffer, mode="w") as f:
        for axis, values in (
            ("latitude", 90 - (np.arange(6) + 0.5) / 12 + shift),
            ("longitude", (np.arange(6) + 0.5) / 12 - 180),
        ):
            f.createDimension(axis, 6)
            f.createVariable(axis, "d", (axis,))[:] = values
        # The fifth point has positive area and no calendar. The sixth has
        # a calendar and no harvested area. Neither can enter a climate average.
        for key, units, row in [
            ("plant", b"day of year", [31, 31.5, 335, 0.5, -999, 15]),
            ("harvest", b"day of year", [181, 181, 31, 182, -999, 60]),
            ("tot.days", b"days", [150 + duration, 149.5, 61, 181.5, -999, 45]),
            ("harvested.area", unit, [8, 1, 1, 1, 60, -999]),
            ("index", b"index", [10, 11, 12, 13, -999, 14]),
            ("political.level", b"", [1, 2, 1, 3, -999, 1]),
        ]:
            var = f.createVariable(key, "f", ("latitude", "longitude"))
            var.units = units
            var._FillValue = np.float32(-999)
            var[:] = np.full((6, 6), -999, dtype="f")
            var[0] = row
        f.flush()
        data = buffer.getvalue()
    path = tmp_path / "synthetic.nc.gz"
    path.write_bytes(gzip.compress(data, mtime=0))
    return path


def test_native_area_units_and_month_edges(tmp_path, monkeypatch):
    pairs, levels, area = calendar._read(_synthetic(tmp_path, monkeypatch))
    assert pairs[0].tolist() == [6, 18, 133, 7, 0, 0]
    assert levels[0].tolist() == [1, 2, 1, 3, 0, 0]
    assert area[0].tolist() == [800, 100, 100, 100, 6000, 0]
    a, b, w = calendar._aggregate(pairs, area)
    assert (a.item(), b.item(), w.item()) == (1, 6, 800)


@pytest.mark.parametrize("changes", [dict(unit=b"ha"), dict(shift=0.5), dict(duration=1)])
def test_wrong_grid_units_or_inconsistent_dates_rejected(tmp_path, monkeypatch, changes):
    with pytest.raises(ValueError):
        calendar._read(_synthetic(tmp_path, monkeypatch, **changes))


def test_keep_joint_cycle_by_area_and_reject_ties_and_pluralities():
    pairs = np.zeros((12, 12), dtype=np.uint8)
    hectares = np.ones(pairs.shape)
    pairs[:6, :6] = 8
    pairs[0, 0] = 133
    hectares[0, 0] = 37
    pairs[:3, 6:] = 9
    pairs[3:6, 6:] = 10
    pairs[6:, 0] = [11, 11, 12, 12, 19, 19]
    sow, harvest, weights = calendar._aggregate(pairs, hectares)
    assert sow.tolist() == [[12, 0], [0, 0]]
    assert harvest.tolist() == [[1, 0], [0, 0]]
    assert weights.tolist() == [[37, 0], [0, 0]]


def test_wheat_excludes_incompatible_observations_without_double_counting():
    spring = np.array([9, 9, 9, 9, 9, 0, 0], dtype=np.uint8)
    winter = np.array([115, 115, 115, 9, 0, 115, 0], dtype=np.uint8)
    levels = np.array([1, 1, 2, 1, 1, 0, 0], dtype=np.uint8)
    other = np.array([1, 2, 1, 1, 0, 1, 0], dtype=np.uint8)
    chosen = calendar._wheat(spring, levels, winter, other)
    assert chosen.tolist() == [0, 115, 9, 9, 9, 115, 0]


def test_empty_grid_does_not_infer_values_and_rejects_misalignment():
    for layer in calendar._aggregate(np.zeros((12, 6), dtype=np.uint8), np.ones((12, 6))):
        assert layer.shape == (2, 1)
        assert not layer.any()
    with pytest.raises(ValueError):
        calendar._aggregate(np.zeros((6, 6), dtype=np.uint8), np.ones((6, 12)))


def test_refuse_unverified_local_archives(tmp_path):
    (tmp_path / ("Wheat" + calendar.SUFFIX)).write_bytes(b"partial")
    with pytest.raises(ValueError, match="Archive SAGE"):
        calendar.collect(tmp_path)
