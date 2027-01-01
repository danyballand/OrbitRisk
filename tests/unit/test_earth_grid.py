"""Audit the fixed station filter, seasonal reductions and bundled global grid."""

import gzip
import json
import math
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import earth_grid as grid
from orbitrisk.catalog import earth_grid_build as build


def test_snapshot_covers_only_consistently_supported_land():
    data = grid.load()
    assert data["years"] == list(range(1982, 2026))
    assert np.array_equal(data["lat"], np.arange(89, -90, -2))
    assert np.array_equal(data["lon"], np.arange(-179, 180, 2))
    assert data["mask"].shape == (360, 720) and data["mask"].sum() == 31615
    cells = data["mask"].reshape(90, 4, 180, 4).any(axis=(1, 3))
    assert cells.sum() == 2598 and np.array_equal(cells, data["area"] > 0)
    assert np.count_nonzero(data["land"]) == 5219
    assert (data["area"] <= data["land"]).all()
    assert ((data["land"] > data["area"]) & cells).sum() == 624
    assert round(data["area"].sum()) == 64_392_893
    assert round(data["land"].sum()) == 146_376_849
    for name in grid.LAYERS:
        assert data[name].shape == (44, 90, 180)
        assert np.isfinite(data[name][:, cells]).all()
        assert np.isnan(data[name][:, ~cells]).all()
        assert not data[name].flags.writeable
    # 2025, centres 45° N 1° W (France) and 29° S 51° W (Brazil).
    assert data["rain"][-1, 22, 89] == pytest.approx(896.528, abs=0.001)
    assert data["long"][-1, 59, 64] == pytest.approx(20.8354, abs=0.0001)
    assert len(data["meta"]["files"]) == 20
    assert "ODbL" in data["meta"]["license"]


def test_full_sphere_and_partial_pixels():
    full = np.ones((360, 720), dtype=bool)
    area = grid.surface(full)
    assert area.sum() == pytest.approx(4 * math.pi * 6371.0088**2)
    assert area[0, 0] == pytest.approx(area[-1, -1])
    assert area[0, 0] < area[1, 0] < area[44, 0]
    full[:] = False
    full[0, 0] = True
    assert 0 < grid.surface(full)[0, 0] < area[0, 0] / 16
    with pytest.raises(ValueError):
        grid.surface(full.T)


def test_one_missing_station_month_removes_pixel_for_every_profile():
    stations = np.ones((540, 4), dtype=np.int32)
    south = np.array([True, False, False, True])
    stations[9, :2] = 0  # October 1981 matters only in the south.
    stations[2025 * 12 - 1981 * 12 + 9, 2:] = 0  # October 2025 only in the north.
    assert build.supported(stations, south, "tmp").tolist() == [False, True, False, True]
    assert build.supported(stations, south, "pre").tolist() == [True, True, False, False]
    with pytest.raises(ValueError, match="incomplet"):
        build.supported(stations[:-1], south, "tmp")


def test_southern_calendar_leap_year_and_monthly_rain():
    land = np.zeros((360, 720), dtype=bool)
    land[0, 719] = land[359, 0] = True  # Input ASCII starts in the south.
    keep = np.ones(2, dtype=bool)
    values = np.zeros((540, 2), dtype=np.int32)
    values[9] = 100
    values[37] = 200  # February 1984, southern long season only.
    values[15] = 300  # April 1982, both long seasons.
    layers = build.aggregate(values, keep, land, "tmp")
    assert layers["long"][2, -1, -1] == pytest.approx(20 * 29 / 213)
    assert layers["short"][2, -1, -1] == 0
    assert layers["short"][0, -1, -1] == pytest.approx(10 * 31 / 123)
    assert layers["long"][0, 0, 0] == pytest.approx(30 * 30 / 214)
    assert layers["long"][0, -1, -1] == pytest.approx((10 * 31 + 30 * 30) / 212)
    rain = build.aggregate(values, keep, land, "pre")["rain"]
    assert rain[0, 0, 0] == rain[0, -1, -1] == 30
    assert rain[2, -1, -1] == 20
    assert np.isnan(rain[0, 0, -1])


def test_aggregation_weights_latitude_and_excludes_unsupported_pixels():
    land = np.zeros((360, 720), dtype=bool)
    land[0, :2] = land[1, 0] = True
    values = np.zeros((540, 3), dtype=np.int32)
    values[12] = [100, 9999, 200]
    rain = build.aggregate(values, np.array([True, False, True]), land, "pre")["rain"]
    weights = np.cos(np.deg2rad([-89.75, -89.25]))
    assert rain[0, -1, 0] == pytest.approx(np.average([10, 20], weights=weights))
    assert rain[1, -1, 0] == 0


def test_ascii_checks_dimensions_ranges_and_land():
    ocean = b"    -999"
    row = ocean * 720 + b"\n"
    body = b"   33121" + row[8:] + row * 359
    pixels, values = build.decode(gzip.compress(body), 1, "dat", "pre")
    assert pixels.sum() == 1 and values.tolist() == [[33121]]
    with pytest.raises(ValueError, match="hors plage"):
        build.decode(gzip.compress(body), 1, "stn", "pre")
    with pytest.raises(ValueError, match="Dimensions"):
        build.decode(gzip.compress(body[:-1]), 1, "dat", "pre")
    with pytest.raises(ValueError, match="Masque"):
        build.decode(gzip.compress(body + row * 360), 2, "dat", "pre")


def test_missing_or_changed_sources_never_trigger_silent_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "urlopen", lambda *a, **k: pytest.fail("unexpected network"))
    source = grid.load()["meta"]["files"][0]
    url, digest = source["url"], source["sha256"]
    with pytest.raises(ValueError, match="absent"):
        build.acquire(tmp_path, url, False, digest)
    (tmp_path / url.rsplit("/", 1)[1]).write_bytes(b"bad")
    with pytest.raises(ValueError, match="incompatible"):
        build.acquire(tmp_path, url, True, digest)


@pytest.mark.parametrize("bad", ["sha256", "years", "files"])
def test_snapshot_rejects_relabelled_or_damaged_input(tmp_path, bad):
    with ZipFile(grid.SNAPSHOT) as z:
        members = {k: z.read(k) for k in z.namelist()}
    info = json.loads(members["sources.json"])
    if bad == "sha256":
        members["support.npy"] += b"!"
    else:
        info[bad].reverse()
        members["sources.json"] = json.dumps(info).encode()
    with pytest.raises(ValueError, match="incompatible|Empreinte"):
        build.save(members, tmp_path / "edition.zip")
    assert not (tmp_path / "edition.zip").exists()
