import gzip
import hashlib
import io
from datetime import date
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlsplit

import numpy as np
import pytest
from scipy.io import netcdf_file

from orbitrisk.catalog import atlas_weather as weather


def subset(url, *, shift=0, delay=0, version="v1.1", unit=None):
    """Make a small NCSS NetCDF response with real packing and grid conventions."""
    params = dict(parse_qsl(urlsplit(url).query))
    var = params["var"]
    start, end = int(params["time_start"][:4]), int(params["time_end"][:4])
    assert float(params["west"]) < float(params["east"])
    assert float(params["south"]) < float(params["north"])
    w, e = (round(float(params[key]) * 30 - 0.5) for key in ("west", "east"))
    n, s = (round(float(params[key]) * 30 + 0.5) for key in ("north", "south"))
    days = [
        (date(y, m, 1) - date(1900, 1, 1)).days + delay
        for y in range(start, end + 1)
        for m in range(1, 13)
    ]
    axes = {
        "time": days,
        "lat": (np.arange(n, s - 1, -1) - 0.5) / 30 - 1 / 7200,
        "lon": (np.arange(w, e + 1) + 0.5) / 30 - 1 / 7200 + shift,
    }
    data = io.BytesIO()
    with netcdf_file(data, "w") as ds:
        ds.version = version
        ds.id = weather.DOI
        for key, values in axes.items():
            ds.createDimension(key, len(values))
            ds.createVariable(key, "d", (key,))[:] = values
        ds.variables["time"].units = "days since 1900-01-01 00:00:00"
        temp = var in ("tmin", "tmax")
        layer = ds.createVariable(var, "i" if var == "ppt" else "h", tuple(axes))
        layer.units = unit or ("W/m^2" if var == "srad" else "degC" if temp else "mm")
        layer._FillValue = np.int32(-2147483648) if var == "ppt" else np.int16(-32768)
        layer.scale_factor = np.float64(0.01 if temp else 0.1)
        layer.add_offset = np.float64(-99 if temp else 0)
        layer[:] = {
            "ppt": 100 + start - 2020,
            "def": 9,
            "tmin": 10800,
            "tmax": 11600,
            "srad": 2031,
        }[var]
        if var in ("tmin", "ppt", "srad"):
            layer[0, 0, 0] = layer._FillValue
        ds.flush()
        return data.getvalue()


@pytest.fixture
def download(tmp_path, monkeypatch):
    monkeypatch.setattr(weather, "ROOT", tmp_path)
    fetch = Mock(side_effect=lambda url, progress: subset(url))
    monkeypatch.setattr(weather, "_download", fetch)
    return fetch


def test_packed_months_split_by_year_and_cache_integrity(download, monkeypatch, tmp_path):
    monkeypatch.setattr(weather, "MAX_VALUES", 2 * 3 * 12)
    args = (-2, 45, 3, 2, 2020, 2021, Mock())
    report = weather.grid(*args)
    assert report["temp"].shape == (24, 2, 3)
    assert np.isnan(report["temp"][0, 0, 0]) and np.isnan(report["rain"][0, 0, 0])
    np.testing.assert_allclose(report["temp"][:, 1, 2], 13)
    np.testing.assert_allclose(report["deficit"], 0.9)
    np.testing.assert_allclose(report["rain"][:12, 1, 1], 10)
    np.testing.assert_allclose(report["rain"][12:, 1, 1], 10.1)
    assert len(report["requests"]) == download.call_count == 8
    entry = report["requests"][0]
    assert entry["sha256"] == hashlib.sha256(subset(entry["url"])).hexdigest()
    cached = weather.grid(*args)
    np.testing.assert_equal(report["rain"], cached["rain"])
    assert download.call_count == 8
    next(tmp_path.glob("*.nc.gz")).write_bytes(gzip.compress(b"invalid"))
    with pytest.raises(ValueError, match="Empreinte"):
        weather.grid(*args)


def test_native_edges_singletons_and_polar_gaps(download):
    for west, north, missing in ((-180, 2447 / 30, 0), (5399 / 30, -1696 / 30, 1)):
        data = weather.grid(west, north, 1, 2, 2020, 2020, Mock())["rain"]
        assert data.shape == (12, 2, 1) and np.isnan(data[:, missing]).all()
        assert data[1, 1 - missing, 0] == 10
    assert download.call_count == 8
    for width, height in ((181, 1), (1, 181)):
        grid = weather.grid(-3, 90, width, height, 1980, 2025, Mock())
        assert np.isnan(grid["temp"]).all()
    assert download.call_count == 8


@pytest.mark.parametrize(
    "changes", [dict(shift=1 / 30), dict(delay=1), dict(version="v1.0"), dict(unit="cm")]
)
def test_mismatched_response_never_cached(download, tmp_path, changes):
    download.side_effect = lambda url, progress: subset(url, **changes)
    with pytest.raises(ValueError, match="TerraClimate"):
        weather.grid(0, 0, 2, 2, 2000, 2001, Mock())
    assert not list(tmp_path.iterdir())


def test_validation_cancellation_and_quota(download):
    for args in (
        (0.01, 0, 1, 1, 2000, 2001),
        (180, 0, 1, 1, 2000, 2001),
        (0, 0, 182, 1, 2000, 2001),
        (0, 0, 160, 150, 2000, 2001),
        (0, 0, 2, 1, 2025, 2024),
        (0, 0, 1, 1, 1979, 2025),
    ):
        with pytest.raises(ValueError):
            weather.grid(*args, Mock())
    with pytest.raises(InterruptedError):
        weather.grid(0, 0, 2, 1, 2021, 2023, Mock(side_effect=InterruptedError))
    download.assert_not_called()
    download.side_effect = HTTPError(weather.BASE, 429, "Quota", {}, None)
    with pytest.raises(HTTPError) as error:
        weather.grid(0, 0, 2, 1, 2021, 2023, Mock())
    assert error.value.code == 429 and download.call_count == 1


def test_solar_flux_is_separate_and_validates_units(download):
    flux = weather.solar(0, 0, 1, 1, 2020, 2021, Mock())
    assert download.call_count == 1 and flux["requests"][0]["variable"] == "srad"
    assert np.isnan(flux["solar"][0, 0, 0])
    np.testing.assert_allclose(flux["solar"][1:], 203.1)
    download.side_effect = lambda url, progress: subset(url, unit="mm")
    with pytest.raises(ValueError, match="srad"):
        weather.solar(0, 0, 1, 1, 2022, 2023, Mock())
