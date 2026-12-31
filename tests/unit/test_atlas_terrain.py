import io
import math
from unittest.mock import Mock

import numpy as np
import pytest
from pyproj import Geod
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import box

from orbitrisk.catalog import atlas_terrain as dem


def test_native_spacing_matches_wgs84_and_width_changes_with_latitude():
    assert [dem._width(y) for y in [49, 50, -51, 60, 70, 80, 85]] == [
        1200,
        800,
        800,
        600,
        400,
        240,
        120,
    ]
    assert dem._prefix(-52, -30) == "Copernicus_DSM_COG_30_S30_00_W052_00"
    geod = Geod(ellps="WGS84")
    for y in [-54, 0, 45, 63, 79]:
        w = dem._width(y)
        dx, dy = dem._spacing(np.array([y]), w)
        assert dx[0] == pytest.approx(geod.inv(0, y, 1 / w, y)[2], rel=1e-8)
        assert dy[0] == pytest.approx(geod.inv(0, y, 0, y + 1 / 1200)[2], rel=1e-6)


@pytest.mark.parametrize(
    "latitude,slope,angle,exposed",
    [
        (45, 0, 0, False),
        (45, 1.9, 0, False),
        (45, 2, 60, True),
        (45, 8, -61, False),
        (45, 12, 180, False),
        (-45, 12, 180, True),
        (-45, 8, 0, False),
    ],
)
def test_horn_planar_surface_and_exposure_cone(latitude, slope, angle, exposed):
    # angle is measured from due south. The centre of this plane has known gradients.
    lat = latitude + (2 - np.arange(5)) / 1200
    dx, dy = dem._spacing(lat, 1200)
    row, col = np.indices((5, 1200))
    grade = math.tan(math.radians(slope))
    z = grade * (
        (col - 600) * dx[2] * math.sin(math.radians(angle))
        + (2 - row) * dy[2] * math.cos(math.radians(angle))
    )
    angles, facing = dem._gradients(z, lat)
    assert angles[2, 600] == pytest.approx(slope, abs=1e-10)
    assert bool(facing[2, 600]) is exposed
    assert np.isnan(angles[[0, -1]]).all() and np.isnan(angles[:, [0, -1]]).all()
    z[2, 600] = np.nan
    angles, facing = dem._gradients(z, lat)
    assert np.isnan(angles[1:4, 599:602]).all()
    assert not facing[1:4, 599:602].any()


def test_water_mask_removes_ocean_lakes_and_rivers_not_low_land(monkeypatch):
    monkeypatch.setattr(dem, "HEIGHT", 4)
    monkeypatch.setattr(dem, "_width", lambda y: 4)

    def geotiff(data, x=-0.125):
        with MemoryFile() as mem:
            with mem.open(
                driver="GTiff",
                width=4,
                height=4,
                count=1,
                crs="EPSG:4326",
                dtype="float32",
                nodata=-9999,
                transform=from_origin(x, 1.125, 0.25, 0.25),
            ) as dst:
                dst.write(np.array(data, dtype="float32"), 1)
            return mem.read()

    files = {
        "DEM": geotiff([[-2, 0, 30, 40], [0, -9999, 0, 0], [1, 1, 1, 1], [1, 1, 1, 1]]),
        "WBM": geotiff([[0, 1, 2, 3]] + [[0, 0, 0, 0]] * 3),
    }
    monkeypatch.setattr(dem, "_file", lambda name: files[name[-7:-4]])
    result = dem._surface(0, 0)
    assert result[0, 0] == -2 and result[1, 0] == 0
    assert np.isnan(result[0, 1:]).all() and np.isnan(result[1, 1])
    files["WBM"] = geotiff(np.zeros((4, 4)), x=0)
    with pytest.raises(ValueError, match="Grille"):
        dem._surface(0, 0)


def test_exposure_denominator_includes_flat_centres_and_respects_holes(monkeypatch):
    z = np.full((120, 120), 123.0)
    mask = np.zeros(z.shape, bool)
    mask[4:6, 4:8] = True
    slope = np.where(mask, 10.0, 0.0)
    slope[7, 7] = np.nan
    monkeypatch.setattr(dem, "_gradients", lambda *_: (slope, mask))
    zone = box(0, 0, 1, 1).difference(box(0.062, 0.93, 0.1, 0.975))
    data = dem._aggregate(zone, 0, 0, z)
    assert data["samples"][1, 1] == 15
    assert data["coverage"][1, 1] == pytest.approx(15 / 16 * 100)
    assert data["elevation"][1, 1] == 123
    assert data["exposure"][1, 1] == pytest.approx(8 / 15 * 100)
    assert data["slope"][1, 1] == pytest.approx(80 / 15)
    assert np.isnan(data["coverage"][1, 2])
    assert data["exposure"][1, 3] == 0


def test_degree_boundaries_and_missing_ocean(monkeypatch):
    monkeypatch.setattr(dem, "HEIGHT", 120)
    monkeypatch.setattr(dem, "_width", lambda y: 120)
    inventory = [dem._prefix(x, y) + "_DEM" for x, y in [(-1, 1), (0, 1), (0, 0)]]
    monkeypatch.setattr(dem, "_file", lambda key: "\r\n".join(inventory).encode())
    source = Mock(side_effect=lambda x, y: np.full((120, 120), 10.0 * y + x))
    monkeypatch.setattr(dem, "_surface", source)
    step = 1 / 30
    zone = box(-step, 1 - step, step, 1 + step)
    result = dem.terrain(zone, -step, 1 + step, step, 2, 2, Mock())
    np.testing.assert_allclose(result["elevation"], [[9, 10], [np.nan, 0]])
    assert result["samples"][1, 0] == 0 and result["coverage"][1, 0] == 0
    assert result["exposure"][1, 1] == 0 and np.isnan(result["exposure"][1, 0])
    assert result["exposure_min_slope_deg"] == 2
    assert result["exposure_half_angle_deg"] == 60
    assert source.call_count == 3
    with pytest.raises(ValueError, match="décalée"):
        dem.terrain(zone, -step / 2, 1 + step, step, 2, 2, Mock())


def test_source_cache_integrity_and_size_bound(monkeypatch, tmp_path):
    monkeypatch.setattr(dem, "ROOT", tmp_path)
    fetch = Mock(side_effect=lambda *a, **kw: io.BytesIO(b"sample"))
    monkeypatch.setattr(dem, "urlopen", fetch)
    assert dem._file("tileList.txt") == dem._file("tileList.txt") == b"sample"
    assert fetch.call_count == 1
    monkeypatch.setattr(dem, "CACHE_LIMIT", 6)
    assert dem._file("tile2") == b"sample"
    (path,) = tmp_path.iterdir()
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="incohérent"):
        dem._file("tileList.txt")
