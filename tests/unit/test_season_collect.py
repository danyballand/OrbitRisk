"""Offline collection tests, including actual edge cases found over Générac and Talcy."""

import json
from email.message import Message
from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError

import numpy as np
import pytest

from orbitrisk.catalog import parcel_imagery as imagery
from orbitrisk.catalog import season_collect as collect

GRID = {"crs": 32631, "transform": [10, 0, 391020, 0, -10, 5343040]}


def item(name="s2", day=8, clouds=0, month=3):
    assets = {}
    for key in ("red", "nir", "swir16", "scl"):
        res = 10 if key in ("red", "nir") else 20
        assets[key] = {
            "href": imagery.sentinel.HOSTS[imagery.COLLECTION] + f"{name}/{key}.tif",
            "raster:bands": [dict(scale=1e-4, offset=-0.1)],
            "proj:shape": [2560 // res] * 2,
            "proj:transform": [res, 0, 391020, 0, -res, 5343040],
        }
    return {
        "id": name,
        "collection": "sentinel-2-l2a",
        "bbox": [0.28, 47.73, 1.79, 48.74],
        "properties": {
            "datetime": f"2025-{month:02d}-{day:02d}T11:00:00Z",
            "proj:epsg": 32631,
            "eo:cloud_cover": clouds,
            "s2:processing_baseline": "05.10",
            "earthsearch:boa_offset_applied": True,
        },
        "assets": assets,
    }


def test_one_complete_tile_per_half_month_with_deterministic_ties():
    partial = item("partial")
    partial["assets"]["swir16"]["proj:shape"][1] -= 1
    other = item("adjacent")
    other["properties"]["proj:epsg"] = 32630
    rows = [
        partial,
        other,
        item("outside", month=9),
        item("a", day=15, clouds=1),
        item("b", day=16, clouds=3),
        item("c", day=23, clouds=3),
        item("d", day=23, clouds=3),
    ]
    result = collect.select(rows, 2025, GRID)
    assert result == collect.select(rows[::-1], 2025, GRID)
    assert {k: v["id"] for k, v in result.items()} == {(3, 1): "a", (3, 2): "c"}


def test_smaller_search_windows_on_gateway_failure_and_no_quota_retry(monkeypatch):
    def page(records):
        return BytesIO(json.dumps({"features": records}).encode())

    bad = item("bad")
    bad["assets"]["swir16"]["href"] = "https://example.com/B11.tif"
    fetch = Mock(
        side_effect=[
            HTTPError("", 502, "gateway", Message(), None),
            page([bad, item()]),
            page([]),
            page([]),
            HTTPError("", 429, "quota", Message(), None),
        ]
    )
    monkeypatch.setattr(imagery, "urlopen", fetch)
    assert imagery.candidates(1.55, 48.22, 2025, season=True) == [item()]
    assert "2025-03-01T" in fetch.call_args_list[1].args[0]
    assert "2025-08-31T" in fetch.call_args_list[3].args[0]
    with pytest.raises(HTTPError) as err:
        imagery.candidates(1.55, 48.22, 2025, season=True)
    assert err.value.code == 429 and fetch.call_count == 5


def test_swir_calibrated_with_native_grid_and_recover_corrupt_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(collect, "ROOT", tmp_path)
    search = Mock(return_value=[item()])
    monkeypatch.setattr(imagery, "candidates", search)

    def band(url, epsg, transform, resolution):
        assert resolution == (20 if url.endswith(("scl.tif", "swir16.tif")) else 10)
        values = np.full((256, 256), 4 if "scl.tif" in url else 3000, dtype=np.uint16)
        values[0, 0] = 0
        return values

    read = Mock(side_effect=band)
    monkeypatch.setattr(imagery, "_band", read)
    for _ in range(2):
        collect.collect("28", 2025, GRID)
    assert search.call_count == 1 and read.call_count == 4
    file = tmp_path / "28-2025/3-1.npz"
    with np.load(file) as arrays:
        assert arrays["swir16"][1, 1] == pytest.approx(0.3)
        assert np.isnan(arrays["swir16"][0, 0])
    file.write_bytes(b"partial")
    collect.collect("28", 2025, GRID)
    assert read.call_count == 8 and collect._cached(file, item(), GRID)
    assert not collect._cached(file, item("other"), GRID)
