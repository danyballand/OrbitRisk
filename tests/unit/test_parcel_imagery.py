"""Small offline STAC and GeoTIFF fixtures for parcel windows."""

import json
from contextlib import ExitStack
from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError

import numpy as np
import pytest
from rasterio.errors import RasterioIOError
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.catalog import parcel_imagery as imagery

POINT = (1.55, 48.22)
GRID = Affine(10, 0, 391020, 0, -10, 5343040)


def scene(name="S2A_31UCP", day=15, clouds=1, year=2025):
    return {
        "id": name,
        "collection": "sentinel-2-l2a",
        "bbox": [0.28, 47.73, 1.79, 48.74],
        "properties": {
            "datetime": f"{year}-05-{day:02d}T11:00:00Z",
            "eo:cloud_cover": clouds,
            "proj:epsg": 32631,
            "s2:processing_baseline": "05.10",
            "earthsearch:boa_offset_applied": True,
        },
        "assets": {
            k: {
                "href": imagery.sentinel.HOSTS[imagery.COLLECTION] + f"{name}/{k}.tif",
                "raster:bands": [dict(scale=1e-4, offset=-0.1, nodata=0)],
            }
            for k in ("red", "nir", "scl")
        },
    }


def test_search_checks_footprint_dates_hosts_calibration_and_sort_order(monkeypatch):
    partial, foreign, ambiguous = scene("partial"), scene("foreign"), scene("ambiguous")
    partial["bbox"][0] = 1.549  # Point covered but not the entire 2560 m window.
    foreign["assets"]["nir"]["href"] = "https://example.org/B08.tif"
    ambiguous["properties"]["earthsearch:boa_offset_applied"] = False
    items = [
        scene("D", 1, 0),
        scene("C", 12),
        scene("B", 16),
        scene("A", 14),
        partial,
        foreign,
        ambiguous,
        scene(year=2024),
        scene(day=32),
        {},
    ]
    doc = dict(features=items, numberMatched=len(items), links=[dict(rel="next")])
    fetch = Mock(return_value=BytesIO(json.dumps(doc).encode()))
    monkeypatch.setattr(imagery, "urlopen", fetch)
    result = imagery.candidates(*POINT, 2025)
    assert [r["id"] for r in result] == ["D", "A", "B", "C"]
    assert "collections=sentinel-2-l2a" in fetch.call_args.args[0]
    assert "2025-05-01T00:00:00Z/2025-05-31T23:59:59" in fetch.call_args.args[0]


@pytest.mark.parametrize("args", [(181, 48, 2025), (1, float("nan"), 2025), (*POINT, 2017)])
def test_bad_request_stops_before_search(monkeypatch, args):
    fetch = Mock()
    monkeypatch.setattr(imagery, "urlopen", fetch)
    with pytest.raises(ValueError):
        imagery.candidates(*args)
    fetch.assert_not_called()


def test_incomplete_search_is_not_a_gap(monkeypatch):
    fetch = Mock(return_value=BytesIO(b'{"features":[],"numberMatched":1}'))
    monkeypatch.setattr(imagery, "urlopen", fetch)
    with pytest.raises(OSError, match="incomplète"):
        imagery.candidates(*POINT, 2023)


@pytest.fixture
def images(monkeypatch):
    with ExitStack() as stack:
        files = {}
        for key in ("red", "nir", "scl"):
            res = 20 if key == "scl" else 10
            side = 2560 // res + 4
            if key == "scl":
                data = np.full((side, side), 4, dtype="uint8")
                data[2, 2:4] = [8, 9]
            else:
                data = np.full((side, side), 1500 if key == "red" else 6500, dtype="uint16")
                data[2, 2] = 0
            mem = stack.enter_context(MemoryFile())
            with mem.open(
                driver="GTiff",
                width=side,
                height=side,
                count=1,
                dtype=data.dtype,
                transform=Affine(res, 0, GRID.c - 2 * res, 0, -res, GRID.f + 2 * res),
                crs="EPSG:32631",
            ) as dst:
                dst.write(data, 1)
            files[key] = mem
        reader = Mock(side_effect=lambda url: files[url.rsplit("/", 1)[1][:-4]].open())
        monkeypatch.setattr(imagery.rasterio, "open", reader)
        yield reader


@pytest.mark.parametrize("year", [2018, 2025])
def test_three_bands_align_without_double_correction(images, year):
    item = scene(year=year)
    if year == 2018:
        item["properties"]["s2:processing_baseline"] = "02.07"
        item["properties"]["earthsearch:boa_offset_applied"] = False
    result = imagery.read(item, *POINT)
    assert images.call_count == 3
    assert result["date"] == f"{year}-05-15" and result["id"] == item["id"]
    assert result["transform"] == GRID and result["crs"] == 32631
    for band, value in (("red", 0.15), ("nir", 0.65)):
        a = result[band]
        assert a.shape == (256, 256) and np.isnan(a[0, 0])
        np.testing.assert_allclose(a.ravel()[1:], value)
    scl = result["scl"]
    assert scl.dtype == np.uint8 and scl.shape == (256, 256)
    np.testing.assert_array_equal(scl[:2, :6], [[8, 8, 9, 9, 4, 4]] * 2)
    src = result["source"]
    assert src["cloud_cover"] == 1
    assert src["calibration"]["red"] == dict(scale=1e-4, offset=0)
    assert src["urls"]["scl"] == item["assets"]["scl"]["href"]
    json.dumps(src, allow_nan=False)


def test_partial_or_misaligned_tiles_and_http_quota(images):
    with pytest.raises(ValueError, match="Grille"):
        imagery.read(scene(), 1.60, 48.22)
    images.side_effect = RasterioIOError("HTTP response code: 429")
    with pytest.raises(HTTPError) as error:
        imagery.read(scene(), *POINT)
    assert error.value.code == 429
