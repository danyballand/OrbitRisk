"""API, version dates, common test cases and GIS deliverables of the wine calendar."""

import csv
import hashlib
import io
import json
from datetime import date
from statistics import mean
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import wine_calendar as calendar
from orbitrisk.timeseries import fields

BASE = "/v2/wine-calendar/wine"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(
        app,
        base_url="http://localhost",
        client=("127.0.0.1", 12345),
        headers={"X-API-Key": "dev-orbitrisk-key"},
    )


@pytest.mark.parametrize("suffix", ["", "/export", "/image/33/2025/5/3/ndvi.png"])
def test_wine_calendar_private(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize(
    "slot,expected",
    [
        ("33/2025/5/3/ndvi", 200),
        ("33/2025/8/6/ndmi", 200),
        ("33/2025/5/4/ndvi", 404),
        ("33/2022/8/6/ndmi", 404),
        ("01/2025/5/3/ndvi", 404),
        ("33/2025/9/6/ndmi", 422),
        ("33/2025/8/6/rgb", 422),
    ],
)
def test_wine_calendar_image_cutoff(client, slot, expected):
    result = client.get(f"{BASE}/image/{slot}.png")
    assert result.status_code == expected
    if expected == 200:
        assert result.headers["content-type"] == "image/png"
        assert result.content.startswith(b"\x89PNG")


def test_common_samples_scored_independently(client):
    data = client.get(BASE).json()
    assert data == calendar.report()
    assert len(data["sites"]) == 96 and sum(s["vineyard"] for s in data["sites"]) == 10
    for panel, method, n in [("weather", "weather", 269), ("satellite", "vines", 12)]:
        shared = [
            r
            for s in data["sites"]
            for r in s["seasons"]
            if r["actual"] is not None and all(i[panel]["probabilities"] for i in r["issues"])
        ]
        assert len(shared) == n
        detected = set()
        for i, h in enumerate(range(5, 9)):
            score = data["summary"][panel][i]
            assert score["horizon"] == h and score["common"]["n"] == n
            p = [r["issues"][i][panel]["probabilities"][method] for r in shared]
            metrics = score["common"]["methods"][method]
            actual = [r["actual"] for r in shared]
            assert metrics["brier"] == pytest.approx(
                mean((v - y) ** 2 for v, y in zip(p, actual, strict=True))
            )
            alerts = {j for j, v in enumerate(p) if v >= 0.5}
            assert metrics["tp"] == sum(actual[j] for j in alerts)
            assert score["first_tp"] == sum(actual[j] for j in alerts - detected)
            assert score["first_fp"] + score["first_tp"] == len(alerts - detected)
            detected |= alerts


def test_audit_dates_and_paired_rasters(client):
    response = client.get(BASE + "/export")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    with ZipFile(io.BytesIO(response.content)) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert manifest == calendar.report()
        for name, digest in manifest["files"].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        for name, count in [
            ("predictions", 2120),
            ("months", 500),
            ("overlap", 110),
            ("scores", 56),
        ]:
            assert len(list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))) == count
        assert len(json.loads(z.read("windows.geojson"))["features"]) == 720
        for kind in ("weather", "satellite", "mask", "fixed"):
            for f in json.loads(z.read(kind + "_folds.json")):
                cutoff = date.fromisoformat(f["as_of"])
                for r in f["train"]:
                    assert r["year"] <= cutoff.year - 2
                    assert fields.REGIONS[r["department"]] != f["region"]
                    assert r["available"] < f["as_of"]
                for r in f["test"]:
                    assert fields.REGIONS[r["department"]] == f["region"]
                    assert r["available"] < f["as_of"]
                    assert r["year"] == cutoff.year
                if kind in ("satellite", "mask"):
                    for r in f["train"] + f["test"]:
                        assert r["mask_year"] == r["year"] - 2
                        assert max(r["months"]) == cutoff.month - 2
        land = json.loads(z.read("observations.json"))
        files = [k for k in z.namelist() if k.endswith(".tif")]
        assert len(files) == 118
        for key in files:
            code, y, pos = key.split("/")[1].removesuffix(".tif").split("-")
            w = land[code + "-" + y]["windows"][int(pos)]
            with MemoryFile(z.read(key)) as mem, mem.open() as raster:
                assert raster.count == 17 and raster.crs.to_epsg() == w["crs"]
                assert raster.transform == Affine(*w["transform"])
                assert raster.scales == (0.01,) * 16 + (1.0,)
                assert raster.offsets == (-1.0,) * 16 + (0.0,)
                mask = raster.read(17)
                assert mask.sum() == w["pixels"]
                for s in w["shots"]:
                    n = 4 * (s["month"] - 3) + 2 * (s["half"] - 1) + 1
                    ndvi, ndmi = raster.read([n, n + 1])
                    valid = ndvi != 255
                    assert np.array_equal(valid, ndmi != 255)
                    assert not valid[mask == 0].any()
                    if s["status"] != "ok" or s["available"] >= y + "-08-01":
                        assert not valid.any()
                    else:
                        assert valid.sum() == s["valid_pixels"]
                        for grid, k in ((ndvi, "ndvi"), (ndmi, "ndmi")):
                            assert abs(grid[valid].mean() / 100 - 1 - s[k]) <= 0.005001
