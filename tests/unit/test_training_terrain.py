"""Small native grids around the 50° N Copernicus GLO-90 width transition."""

import json
from unittest.mock import Mock

import numpy as np
import pytest
from shapely.geometry import box

from orbitrisk.catalog import atlas_terrain as dem
from orbitrisk.catalog.training_terrain import collect


@pytest.fixture
def surface(monkeypatch):
    monkeypatch.setattr(dem, "HEIGHT", 5)
    monkeypatch.setattr(dem, "_width", lambda y: 6 if y < 50 else 4)
    tiles = [dem._prefix(0, y) + "_DEM" for y in (49, 50)]
    monkeypatch.setattr(dem, "_file", lambda key: "\n".join(tiles).encode())
    read = Mock(side_effect=lambda x, y, requests: np.full((5, dem._width(y)), 100.0 * (y - 48)))
    monkeypatch.setattr(dem, "_surface", read)
    return read


def test_native_areas_include_width_change_and_coverage_counts_borders(surface):
    result = collect({"33": box(0.01, 49.05, 0.99, 50.99)})
    assert surface.call_count == 2
    assert result["meta"]["attribution"] == dem.ATTRIBUTION
    assert result["meta"]["tiles"] == [dem._prefix(0, y) for y in (49, 50)]
    [row] = result["records"]
    assert row["samples"] == 3 * (4 + 2)
    assert row["exposure"] == 0 and row["slope"] == 0

    # Borders lack a full Horn neighbourhood. They still count towards total area.
    south = np.prod(dem._spacing(np.array([50, 49.8, 49.6, 49.4, 49.2]), 6), axis=0)
    north = np.prod(dem._spacing(np.array([50.8, 50.6, 50.4, 50.2]), 4), axis=0)
    low = 4 * sum(south[1:-1])
    high = 2 * sum(north[:-1])
    assert row["elevation"] == pytest.approx((100 * low + 200 * high) / (low + high))
    assert row["coverage"] == pytest.approx(100 * (low + high) / (5 * sum(south) + 3 * sum(north)))
    json.dumps(result, allow_nan=False)


def test_one_tile_for_multiple_departments_and_joint_terrain_mask(surface, monkeypatch):
    # Three points on one latitude. A south-facing plane, a flat and a masked point.
    monkeypatch.setattr(dem, "_width", lambda _: 8)
    z = np.full((5, 8), 30.0)
    _, dy = dem._spacing(np.array([49.6]), 8)
    z[:, 4:] += (2 - np.arange(5)[:, None]) * dy * np.tan(np.deg2rad(10))
    z[1, 0] = np.nan
    surface.side_effect = None
    surface.return_value = z
    result = collect(
        {
            "2B": box(0.24, 49.59, 0.26, 49.61),
            "2A": box(0.11, 49.59, 0.14, 49.61),
            "33": box(0.61, 49.59, 0.64, 49.61),
            "34": box(1.61, 49.59, 1.64, 49.61),  # Ocean tile absent from the source.
        }
    )
    surface.assert_called_once_with(0, 49, [])
    missing, flat, south, ocean = result["records"]
    for row in (missing, ocean):
        assert row["coverage"] == row["samples"] == 0
        assert all(row[k] is None for k in ("elevation", "slope", "exposure"))
    assert flat["elevation"] == south["elevation"] == 30
    assert flat["exposure"] == flat["slope"] == 0
    assert south["slope"] == 10 and south["exposure"] == 100
    json.dumps(result, allow_nan=False)


def test_invalid_zones_and_missing_inventory(monkeypatch):
    monkeypatch.setattr(dem, "_file", lambda key: b"")
    for zones in ({}, {"33": box(-8, 45, -1, 46)}, {"20": box(8, 41, 9, 42)}):
        with pytest.raises(ValueError, match="Contours"):
            collect(zones)
    with pytest.raises(ValueError, match="Inventaire"):
        collect({"2A": box(8, 41, 9, 42)})
