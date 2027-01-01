"""Access controls, geographic support and unavailable editions."""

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
from orbitrisk.catalog import dated, fields

BASE = "/v2/dated/wheat"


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


@pytest.mark.parametrize("suffix", ["", "/export", "/image/28/2025/1/0/ndvi.png"])
def test_access(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize(
    "suffix", ["28/2026/1/1/ndvi", "28/2025/2/3/ndvi", "28/2025/0/2/ndmi", "28/2025/1/0/rgb"]
)
def test_invalid_image(client, suffix):
    assert client.get(BASE + "/image/" + suffix + ".png").status_code == 422


def test_unavailable_maps_never_leak(client):
    assert client.get(BASE + "/image/28/2022/1/0/ndvi.png").status_code == 404
    response = client.get(BASE)
    assert response.status_code == 200
    data = response.json()
    assert data == dated.report("wheat")
    for s in data["sites"]:
        for y in s["seasons"]:
            for shot in y["shots"]:
                if not shot["visible"]:
                    assert shot["windows"] == [] and not shot["paired"] and shot["reason"]


def test_export_and_satellite_maps_share_grid_and_pixels(client):
    response = client.get(BASE + "/export")
    assert response.status_code == 200
    data = dated.report("wheat")
    assert data["version"][:10] in response.headers["Content-Disposition"]
    with ZipFile(io.BytesIO(response.content)) as z:
        assert z.testzip() is None
        assert data == json.loads(z.read("manifest.json"))
        for k, digest in data["files"].items():
            assert hashlib.sha256(z.read(k)).hexdigest() == digest
        for key, n in [("predictions", 120), ("decisions", 720), ("rotation", 120), ("scores", 15)]:
            assert len(list(csv.DictReader(io.StringIO(z.read(key + ".csv").decode())))) == n
        assert not any("-2022-" in k for k in z.namelist())
        for s in data["sites"]:
            for y in s["seasons"]:
                visible = any(o["visible"] for o in y["shots"])
                for pos, zone in enumerate(s["zones"]):
                    name = f"rasters/{s['code']}-{y['year']}-{pos}.tif"
                    assert (name in z.namelist()) == visible
                    if not visible:
                        continue
                    with MemoryFile(z.read(name)) as f, f.open() as raster:
                        assert raster.count == 4 and raster.crs.to_epsg() == zone["crs"]
                        left, top = zone["transform"][2::3]
                        assert raster.transform == Affine(20, 0, left, 0, -20, top)
                        for i, shot in enumerate(y["shots"]):
                            for j, index in enumerate(("ndvi", "ndmi")):
                                raw = raster.read(i * 2 + j + 1)
                                valid = raw != 255
                                if not shot["visible"]:
                                    assert not valid.any()
                                    continue
                                stats = shot["windows"][pos]
                                assert valid.sum() == stats["valid_pixels"]
                                if stats[index] is not None:
                                    assert (
                                        abs(raw[valid].mean() * 0.01 - 1 - stats[index]) < 0.00501
                                    )
                                if s["code"] == "28" and y["year"] == 2025 and i == 0:
                                    png = client.get(BASE + f"/image/28/2025/1/{pos}/{index}.png")
                                    assert png.status_code == 200
                                    with MemoryFile(png.content) as pic, pic.open() as source:
                                        expected = fields._palette(index)[np.where(valid, raw, 254)]
                                        assert np.array_equal(
                                            expected, source.read().transpose(1, 2, 0)
                                        )
