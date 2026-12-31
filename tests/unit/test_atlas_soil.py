import hashlib
import json
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pytest
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from shapely.geometry import box

from orbitrisk.catalog import atlas_soil as soil

STEP = 1 / 30
ARGS = (box(0, 0, 1.48 * STEP, STEP), 0, STEP, STEP, 2, 1)
PACKED = {"phh2o": 63, "clay": 201, "sand": 450, "silt": 349, "soc": 312}


def raster(url, offset=0):
    params = parse_qs(urlsplit(url).query)
    assert params["SCALESIZE"] == ["x(30),y(15)"]
    layer = params["COVERAGEID"][0].removesuffix("_0-5cm_mean")
    with MemoryFile() as file:
        with file.open(
            driver="GTiff",
            width=30,
            height=15,
            count=1,
            crs="EPSG:4326",
            transform=Affine(STEP / 15, 0, offset, 0, -STEP / 15, STEP),
            dtype="int16",
        ) as dst:
            dst.write(np.full((15, 30), PACKED[layer], dtype=np.int16), 1)
        return file.read()


@pytest.fixture
def fetch(monkeypatch, tmp_path):
    monkeypatch.setattr(soil, "ROOT", tmp_path)
    download = Mock(side_effect=raster)
    monkeypatch.setattr(soil, "_download", download)
    return download


def test_common_samples_nodata_texture_rounding_and_empty_cells():
    images = {
        key: np.full((2, 6), PACKED[layer], dtype=np.int16) for key, layer in soil.LAYERS.items()
    }
    inside = np.ones((2, 6), dtype=bool)
    inside[:, 4:] = False
    images["ph"][0, 0] = 71
    images["clay"][0, 0] = 202  # sum of 1001 g/kg
    images["clay"][0, 1] = 200  # sum of 999 g/kg
    images["soc"][1, 0] = 0  # WCS background
    images["ph"][1, 1] = -32768
    images["sand"][:, 2:4] = 50  # Inconsistent texture fractions
    result = soil._means(images, inside, 2)
    np.testing.assert_equal(result["samples"], [[2, 0, 0]])
    np.testing.assert_equal(result["coverage"], [[50, 0, np.nan]])
    for k, value in dict(ph=6.7, clay=20.1, sand=45, silt=34.9, soc=31.2).items():
        np.testing.assert_allclose(result[k], [[value, np.nan, np.nan]])


def test_grid_clipping_units_depth_and_integrity(fetch, tmp_path):
    result = soil.soil(*ARGS, Mock())
    assert result["resolution_m"] == 250
    assert result["depth_cm"] == [0, 5]
    np.testing.assert_equal(result["samples"], [[225, 105]])
    np.testing.assert_equal(result["coverage"], [[100, 100]])
    for key, layer in soil.LAYERS.items():
        np.testing.assert_allclose(result[key], PACKED[layer] / 10)
        info = result["requests"][key]
        assert f"COVERAGEID={layer}_0-5cm_mean" in info["url"]
        assert hashlib.sha256(raster(info["url"])).hexdigest() == info["sha256"]
    json.dumps({k: v for k, v in result.items() if not isinstance(v, np.ndarray)}, allow_nan=False)
    soil.soil(*ARGS, Mock())
    assert fetch.call_count == 5
    next(tmp_path.glob("*.tif")).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Empreinte"):
        soil.soil(*ARGS, Mock())


def test_grid_or_quota_error_never_publishes_invalid_data(fetch, tmp_path):
    fetch.side_effect = lambda url: raster(url, offset=0.1)
    with pytest.raises(ValueError, match="incompatible"):
        soil.soil(*ARGS, Mock())
    fetch.side_effect = HTTPError(soil.SOURCE, 429, "Quota", {}, None)
    with pytest.raises(HTTPError) as error:
        soil.soil(*ARGS, Mock())
    assert error.value.code == 429
    assert not list(tmp_path.iterdir())


def test_validation_and_stop_before_first_download(fetch):
    for zone, w, h in ((ARGS[0], 160, 160), (box(0, 0, 1e-5, 1e-5), 2, 1), (ARGS[0], 182, 1)):
        with pytest.raises(ValueError):
            soil.soil(zone, 0, STEP, STEP, w, h, Mock())
    with pytest.raises(InterruptedError):
        soil.soil(*ARGS, Mock(side_effect=InterruptedError))
    fetch.assert_not_called()
