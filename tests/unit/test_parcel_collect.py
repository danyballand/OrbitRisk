"""Offline scene ranking, NDVI validity and resumable annual acquisitions."""

import gzip
import json
from unittest.mock import Mock
from urllib.error import HTTPError

import numpy as np
import pytest
from rasterio.transform import Affine

from orbitrisk.catalog import parcel_collect as collect
from orbitrisk.catalog import parcel_imagery, parcel_rpg

POINT = (1.55, 48.22, 2025)
GRID = Affine(10, 0, 391020, 0, -10, 5343040)


def image(day, clear):
    scl = np.full((10, 10), 9, dtype=np.uint8)
    scl.flat[:clear] = 4
    return dict(
        id=f"S2A_{day}",
        date=f"2025-05-{day:02}",
        crs=32631,
        transform=GRID,
        source={"url": "https://example.org/stac"},
        red=np.full(scl.shape, 0.2),
        nir=np.full(scl.shape, 0.6),
        scl=scl,
    )


def scenes(monkeypatch, days, responses):
    items = [
        {"properties": {"datetime": f"2025-05-{day:02}T11:00:00Z"}, "id": i}
        for i, day in enumerate(days)
    ]
    monkeypatch.setattr(parcel_imagery, "candidates", Mock(return_value=items))
    read = Mock(side_effect=responses)
    monkeypatch.setattr(parcel_imagery, "read", read)
    return read


def test_ndvi_scl_and_radiometric_validity_include_clear_water_and_bare_soil():
    # SCL 4/5/6 are the only acceptable classes. Negative and zero NDVI are meaningful.
    scl = np.array([*range(12), 4, 4, 4, 4, 4, 4, 4], dtype=np.uint8).reshape(1, -1)
    red = np.full(scl.shape, 0.2)
    nir = np.full(scl.shape, 0.6)
    nir[0, 5:7] = [0.2, 0.1]
    red[0, 12:] = [0, -0.1, 0.2, np.nan, 0.2, 0, 0.3]
    nir[0, 12:] = [0, 0.5, -0.1, 0.3, np.inf, 0.3, 0]
    ndvi = collect.index(dict(red=red, nir=nir, scl=scl))
    expected = np.full(scl.shape, np.nan)
    expected[0, 4:7] = [0.5, 0, -1 / 3]
    expected[0, -2:] = [1, -1]
    np.testing.assert_allclose(ndvi, expected, equal_nan=True)
    assert ndvi.dtype == np.float64 and red[0, 13] < 0


def test_first_scene_at_90_percent_stops_search_and_skips_duplicate_days(monkeypatch):
    read = scenes(monkeypatch, [1, 1, 2, 3], [image(1, 89), image(2, 90), image(3, 100)])
    chosen = collect.choose(*POINT)
    assert [call.args[0]["id"] for call in read.call_args_list] == [0, 2]
    assert chosen["id"] == "S2A_2"
    assert chosen["source"]["tested_days"] == {"2025-05-01": 0.89, "2025-05-02": 0.9}


def test_best_local_coverage_wins_among_four_days_with_stable_tie_break(monkeypatch):
    days = [10, 11, 12, 13, 14]
    images = [image(day, n) for day, n in zip(days, [0, 75, 75, 58, 100], strict=True)]
    images[1]["nir"][:] = 0.1  # Low vegetation index is not an exclusion criterion.
    read = scenes(monkeypatch, days, images)
    chosen = collect.choose(*POINT)
    assert read.call_count == len(chosen["source"]["tested_days"]) == 4
    assert chosen["id"] == "S2A_11"


def test_scene_rejection_allows_another_revision_but_does_not_hide_quota(monkeypatch):
    scenes(monkeypatch, [5, 5], [ValueError("grid"), image(5, 95)])
    assert collect.choose(*POINT)["id"] == "S2A_5"
    scenes(monkeypatch, [5], [ValueError("grid")])
    with pytest.raises(ValueError, match="Aucune image"):
        collect.choose(*POINT)
    quota = HTTPError("https://example.org", 429, "quota", {}, None)
    read = scenes(monkeypatch, [5, 6], [quota, image(6, 100)])
    with pytest.raises(HTTPError) as exc:
        collect.choose(*POINT)
    assert exc.value.code == 429 and read.call_count == 1


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(collect, "ROOT", tmp_path)
    monkeypatch.setattr(collect, "SITES", {"28": ("Villars", *POINT[:2])})
    return tmp_path / "28-2025"


def test_cache_persists_aligned_bands_and_metadata_and_resumes_each_source(cache, monkeypatch):
    choose = Mock(return_value=image(4, 95))
    rpg = dict(source=dict(year=2025, crs="EPSG:2154"), parcels=[dict(id="17", code="BTH")])
    fetch = Mock(return_value=rpg)
    monkeypatch.setattr(collect, "choose", choose)
    monkeypatch.setattr(parcel_rpg, "fetch", fetch)
    for mode in ("image", "image", "rpg", "rpg"):
        collect.collect(mode, "28", 2025)
    choose.assert_called_once_with(*POINT)
    fetch.assert_called_once_with(*POINT)
    assert {p.name for p in cache.iterdir()} == {"image.npz", "rpg.json.gz"}
    shared = dict(name="Villars", centre=list(POINT[:2]), year=2025)
    with np.load(cache / "image.npz", allow_pickle=False) as arrays:
        expected = image(4, 95)
        assert set(arrays.files) == {"red", "nir", "scl", "metadata"}
        for key in ("red", "nir", "scl"):
            np.testing.assert_array_equal(arrays[key], expected.pop(key))
        expected["transform"] = list(GRID)[:6]
        assert json.loads(arrays["metadata"].item()) == expected | shared
    assert json.loads(gzip.decompress((cache / "rpg.json.gz").read_bytes())) == rpg | shared


def test_failed_download_is_retryable_and_never_appears_as_complete(cache, monkeypatch):
    choose = Mock(side_effect=[OSError("interrupted"), image(4, 95)])
    monkeypatch.setattr(collect, "choose", choose)
    with pytest.raises(OSError):
        collect.collect("image", "28", 2025)
    path = cache / "image.npz"
    assert not path.exists()
    collect.collect("image", "28", 2025)
    assert path.is_file() and choose.call_count == 2


def test_rebuild_corrupt_or_unrelated_snapshot(cache, monkeypatch):
    cache.mkdir()
    (cache / "image.npz").write_bytes(b"partial")
    (cache / "rpg.json.gz").write_bytes(
        gzip.compress(
            json.dumps(dict(year=2025, source={"year": 2025}, centre=[0, 0], parcels=[])).encode()
        )
    )
    choose = Mock(return_value=image(4, 95))
    fetch = Mock(return_value=dict(source={"year": 2025}, parcels=[]))
    monkeypatch.setattr(collect, "choose", choose)
    monkeypatch.setattr(parcel_rpg, "fetch", fetch)
    for mode in ("image", "rpg", "image", "rpg"):
        collect.collect(mode, "28", 2025)
    assert choose.call_count == fetch.call_count == 1
