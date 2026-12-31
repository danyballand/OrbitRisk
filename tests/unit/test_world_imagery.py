import base64
import hashlib
import json
from io import BytesIO
from urllib.error import HTTPError

import numpy as np
import pytest
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from orbitrisk.catalog import world_imagery as imagery


def item(day, clouds=1, collection=imagery.C1):
    return {
        "id": "S2A_" + day.replace("-", ""),
        "collection": collection,
        "properties": {
            "datetime": day + "T10:00:00Z",
            "eo:cloud_cover": clouds,
            "s2:processing_baseline": "05.09",
            "proj:epsg": 32630,
        },
        "assets": {
            k: {
                "href": imagery.HOSTS[collection] + k + ".tif",
                "raster:bands": [{"scale": 0.0001, "offset": -0.1}],
            }
            for k in (*imagery.BANDS, "scl")
        },
    }


def test_real_grid_and_boa_calibration(tmp_path):
    # C1 reprocessing can apply to pre-2022 dates too. No-data remains missing.
    path = tmp_path / "synthetic.tif"
    pixels = np.full((128, 128), 2300, dtype="uint16")
    pixels[0, 0] = 0
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=128,
        height=128,
        count=1,
        dtype="uint16",
        transform=from_origin(499360, 5000640, 10, 10),
        crs="EPSG:32630",
    ) as dst:
        dst.write(pixels, 1)
    sample = item("2019-07-01")
    sample["assets"]["red"]["href"] = str(path)
    arr = imagery._read(sample, "red", 500000, 5000000)
    assert np.isnan(arr[0, 0])
    assert arr[0, 1] == pytest.approx(0.13)
    sample["collection"] = imagery.LEGACY
    sample["properties"]["earthsearch:boa_offset_applied"] = True
    assert imagery._read(sample, "red", 500000, 5000000)[0, 1] == pytest.approx(0.23)
    sample["properties"]["earthsearch:boa_offset_applied"] = False
    with pytest.raises(ValueError, match="ambigu"):
        imagery._calibration(sample, "red")
    sample["properties"]["s2:processing_baseline"] = "03.00"
    assert imagery._calibration(sample, "red") == (0.0001, 0)


def test_bounded_search_keeps_only_requested_month_and_trusted_cogs(monkeypatch):
    wrong = item("2020-02-01")
    wrong["assets"]["nir"]["href"] = "https://example.com/nir.tif"
    rows = [wrong, item("2020-03-01"), item("2020-02-29", 0), item("2020-02-29", 0)]
    rows.extend(item(f"2020-02-{d:02d}", d) for d in range(2, 10))

    def search(url, timeout):
        assert "2020-02-29T23:59:59" in url and timeout <= 20
        return BytesIO(json.dumps(dict(features=rows)).encode())

    monkeypatch.setattr(imagery, "urlopen", search)
    results = imagery._search(45, 0, "2020-02", 29)
    assert [r["properties"]["eo:cloud_cover"] for r in results] == [0, 2, 3, 4, 5]


def test_scene_selects_local_clear_date_common_pixels_and_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(imagery, "ROOT", tmp_path)
    samples = [item("2022-07-01"), item("2022-07-12", 35)]
    monkeypatch.setattr(imagery, "_search", lambda *_: samples)

    def read(row, key, x, y):
        assert x % 20 == y % 20 == 0
        if row is samples[0]:
            assert key == "scl"
            return np.full((64, 64), 9)
        if key == "scl":
            scl = np.full((64, 64), 4)
            scl[0, :] = 3
            return scl
        if key == "swir16":
            swir = np.full((64, 64), 0.2)
            swir[1, 0] = np.nan
            return swir
        arr = np.full((128, 128), dict(red=0.1, green=0.12, blue=0.05, nir=0.3)[key])
        if key == "red":
            arr[2:4, :2] = 0.25
        return arr

    monkeypatch.setattr(imagery, "_read", read)
    args = (44.85, -0.08, 2022, 7, lambda msg: None)
    row = imagery.scene(*args)
    assert row["date"] == "2022-07-12"
    assert row["ndvi"] == pytest.approx(0.5)
    assert row["ndmi"] == pytest.approx(0.2)
    assert row["coverage"] == (4096 - 65) / 4096
    png = base64.b64decode(row["image"], validate=True)
    assert hashlib.sha256(png).hexdigest() == row["sha256"]
    with MemoryFile(png) as mem, mem.open() as src:
        data = src.read()
        assert data.shape == (4, 128, 128)
        assert np.all(data[3, :2, :] == 0)
        assert data[3, 2, 0] == 0 and data[3, 2, 2] == 255
        assert data[1, 2, 2] > data[0, 2, 2] > data[2, 2, 2]
    monkeypatch.setattr(imagery, "_search", lambda *_: pytest.fail("Not cached"))
    assert imagery.scene(*args) == row
    path = next(tmp_path.glob("*.json"))
    path.write_text(path.read_text().replace("2022-07-12", "2022-06-12"))
    with pytest.raises(ValueError, match="incohérent"):
        imagery.scene(*args)


def test_rate_limit_not_cached_and_cloud_gap_preserved(monkeypatch, tmp_path):
    monkeypatch.setattr(imagery, "ROOT", tmp_path)
    monkeypatch.setattr(imagery, "_search", lambda *_: [item("2023-07-01")])
    args = (48.58, -2.08, 2023, 7, lambda msg: None)

    def limited(*_):
        raise rasterio.errors.RasterioIOError("HTTP response code: 429")

    monkeypatch.setattr(imagery, "_read", limited)
    with pytest.raises(HTTPError) as error:
        imagery.scene(*args)
    assert error.value.code == 429 and not list(tmp_path.iterdir())
    monkeypatch.setattr(imagery, "_read", lambda *_: np.full((64, 64), 8))
    with pytest.raises(ValueError, match="2023-07"):
        imagery.scene(*args)
    monkeypatch.setattr(imagery, "_search", lambda *_: pytest.fail("Not cached"))
    with pytest.raises(ValueError, match="2023-07"):
        imagery.scene(*args)
    with pytest.raises(ValueError, match="limites"):
        imagery.scene(12, 10, 2017, 7, lambda msg: None)
    assert (
        imagery._measure(np.ones((64, 64), bool), [np.zeros((128, 128))] * 4 + [np.zeros((64, 64))])
        is None
    )
