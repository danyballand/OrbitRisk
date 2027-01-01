"""Access, availability, exports and image alignment in the spring replay."""

import csv
import hashlib
import io
import json
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import fields, spring

BASE = "/v2/spring/wine"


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


@pytest.mark.parametrize("suffix", ["", "/export", "/image/33/2025/3/1/ndvi.png"])
def test_access(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wine", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize(
    "suffix", ["33/2026/5/1/ndvi", "33/2025/6/1/ndvi", "33/2025/5/0/ndmi", "33/2025/5/2/rgb"]
)
def test_invalid_image(client, suffix):
    assert client.get(BASE + "/image/" + suffix + ".png").status_code == 422


def test_unavailable_never_served(client):
    for suffix in ["33/2022/3/1/ndvi", "00/2025/4/2/ndmi"]:
        assert client.get(BASE + "/image/" + suffix + ".png").status_code == 404
    response = client.get(BASE)
    assert response.status_code == 200 and response.json() == spring.report("wine")
    for shot in spring.observations(response.json()):
        if not shot["visible"]:
            assert not shot["usable"] and shot["reason"]
            assert all(shot[k] is None for k in ("ndvi", "ndmi", "coverage_pct", "sha256"))


def test_exports_and_maps(client):
    response = client.get(BASE + "/export")
    data = spring.report("wine")
    assert response.status_code == 200
    assert data["version"][:10] in response.headers["Content-Disposition"]
    with ZipFile(io.BytesIO(response.content)) as z:
        assert z.testzip() is None
        assert data == json.loads(z.read("manifest.json"))
        for k, digest in data["files"].items():
            assert hashlib.sha256(z.read(k)).hexdigest() == digest
        for key, n in [
            ("predictions", 240),
            ("observations", 720),
            ("scores", 55),
            ("complete_rain_scores", 55),
            ("complete_rain_predictions", 240),
        ]:
            rows = list(csv.DictReader(io.StringIO(z.read(key + ".csv").decode("utf-8-sig"))))
            assert len(rows) == n
            if key.endswith("predictions"):
                usable = [r for r in rows if r["p_trajectory"] and r["actual"]]
                assert len(usable) == (19 if key.startswith("complete") else 47)
        for site in data["sites"]:
            for row in site["seasons"]:
                shots = [s for m in row["months"] for s in m["shots"]]
                key = f"rasters/{site['code']}-{row['year']}.tif"
                visible = any(s["visible"] for s in shots)
                assert visible == (key in z.namelist())
                if not visible:
                    continue
                with MemoryFile(z.read(key)) as f, f.open() as raster:
                    assert raster.count == 12 and raster.crs.to_epsg() == site["crs"]
                    assert raster.transform == Affine(*site["transform"])
                    assert raster.nodata == 255 and raster.scales == (0.01,) * 12
                    assert raster.offsets == (-1.0,) * 12
                    for i, shot in enumerate(shots):
                        for j, index in enumerate(("ndvi", "ndmi")):
                            n = 2 * i + j + 1
                            raw = raster.read(n)
                            valid = raw != 255
                            assert raster.tags(n)["as_of"] == row["as_of"]
                            if not shot["visible"]:
                                assert not valid.any()
                                continue
                            if shot["usable"]:
                                assert abs(raw[valid].mean() * 0.01 - 1 - shot[index]) < 0.00501
                            if site["code"] == "33" and row["year"] == 2025:
                                path = f"/image/33/2025/{3 + i // 2}/{i % 2 + 1}/{index}.png"
                                png = client.get(BASE + path)
                                assert png.status_code == 200
                                with MemoryFile(png.content) as pic, pic.open() as src:
                                    expected = fields._palette(index)[np.where(valid, raw, 254)]
                                    assert np.array_equal(expected, src.read().transpose(1, 2, 0))
