"""Access controls, mask alignment and missing pixels in the vineyard audit files."""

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
from orbitrisk.catalog import fields, vineyards

BASE = "/v2/vineyards/wine"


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


@pytest.mark.parametrize("suffix", ["", "/export", "/image/33/2025/5/1/ndvi/vineyard.png"])
def test_wine_loopback_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wine", "maize")).status_code == 404
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize(
    "slot",
    [
        "33/2026/5/1/ndvi/zone",
        "33/2022/6/1/ndvi/zone",
        "33/2023/4/0/ndmi/vineyard",
        "33/2024/3/1/rgb/zone",
        "33/2025/5/1/ndvi/annual",
    ],
)
def test_invalid_image(client, slot):
    assert client.get(f"{BASE}/image/{slot}.png").status_code == 422


@pytest.mark.parametrize("slot", ["33/2021/3/1", "33/2022/5/2", "2A/2025/5/1", "51/2024/4/2"])
def test_no_image_for_late_versions_or_unmapped_sites(client, slot):
    for scope in ("zone", "vineyard"):
        assert client.get(f"{BASE}/image/{slot}/ndmi/{scope}.png").status_code == 404


def test_all_observations_and_fixed_masks_match_delivered_grids(client):
    data = client.get(BASE).json()
    assert data == vineyards.report()
    response = client.get(BASE + "/export")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    name = f"orbitrisk-vineyards-wine-{data['version'][:10]}.zip"
    assert name in response.headers["content-disposition"]
    checks = 0
    with ZipFile(io.BytesIO(response.content)) as z:
        assert z.testzip() is None
        assert data == json.loads(z.read("manifest.json"))
        for k, digest in data["files"].items():
            assert hashlib.sha256(z.read(k)).hexdigest() == digest
        for key, n in (("predictions", 530), ("scores", 60), ("observations", 300)):
            rows = list(csv.DictReader(io.StringIO(z.read(key + ".csv").decode())))
            assert len(rows) == n
            if key == "predictions":
                assert sum(bool(r["p_vineyard"]) for r in rows) == 13
                assert sum(bool(r["p_raw"]) for r in rows if r["panel"] == "weather") == 360
            if key == "observations":
                assert sum(r["paired"] == "True" for r in rows) == 115
        assert sum(k.endswith(".tif") for k in z.namelist()) == 50
        for site in data["sites"]:
            if not site["vineyard"]:
                assert all(r["imagery"] is None for r in site["seasons"])
                continue
            fixed = None
            for row in site["seasons"]:
                view = row["imagery"]
                name = f"rasters/{site['code']}-{row['year']}.tif"
                with MemoryFile(z.read(name)) as f, f.open() as raster:
                    assert raster.count == 14 and raster.crs.to_epsg() == view["crs"]
                    assert raster.transform == Affine(*view["transform"])
                    assert raster.scales == (0.01,) * 12 + (1.0, 1.0)
                    assert raster.offsets == (-1.0,) * 12 + (0.0, 0.0) and raster.nodata == 255
                    cells = raster.read(13)
                    actual = raster.read(14)
                    assert cells.sum() == view["pixels"] and actual.sum() == view["current_pixels"]
                    assert (cells & actual).sum() == view["intersection_pixels"]
                    if fixed is not None:
                        assert np.array_equal(fixed, cells)
                    fixed = cells
                    assert (
                        hashlib.sha256(np.packbits(cells).tobytes()).hexdigest()
                        == view["mask_sha256"]
                    )
                    shots = [s for m in view["months"] for s in m["shots"]]
                    for i, s in enumerate(shots):
                        for j, index in enumerate(("ndvi", "ndmi")):
                            pixels = raster.read(2 * i + j + 1)
                            valid = pixels != 255
                            if not s["visible"]:
                                assert not valid.any() and not s["key"] and not s["sha256"]
                                assert all(
                                    v is None for k in ("zone", "vineyard") for v in s[k].values()
                                )
                                continue
                            for scope in ("zone", "vineyard"):
                                keep = valid if scope == "zone" else valid & (cells == 1)
                                assert keep.sum() == s[scope]["valid_pixels"]
                                if s["paired"]:
                                    assert (
                                        abs(pixels[keep].mean() * 0.01 - 1 - s[scope][index])
                                        < 0.00501
                                    )
                                if (site["code"], row["year"], i) != ("33", 2025, 4):
                                    continue
                                image = client.get(f"{BASE}/image/33/2025/5/1/{index}/{scope}.png")
                                assert (
                                    image.status_code == 200
                                    and image.headers["content-type"] == "image/png"
                                )
                                with MemoryFile(image.content) as pic, pic.open() as src:
                                    values = np.where(valid, pixels, 254)
                                    if scope == "vineyard":
                                        values = np.where(cells, values, 255)
                                    assert np.array_equal(
                                        src.read().transpose(1, 2, 0),
                                        fields._palette(index)[values],
                                    )
                                checks += 1
    assert checks == 4


def test_overlap_is_separate_from_forecast_images(client, monkeypatch):
    path = BASE + "/overlap/33/2025.png"
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(BASE + "/overlap/51/2024.png").status_code == 404
    assert client.get(BASE + "/overlap/33/2018.png").status_code == 422
    with ZipFile(io.BytesIO(vineyards.bundle())) as z:
        for name in z.namelist():
            if not name.endswith(".tif"):
                continue
            code, year = name.split("/")[1].removesuffix(".tif").split("-")
            image = client.get(BASE + f"/overlap/{code}/{year}.png")
            assert image.status_code == 200
            with MemoryFile(z.read(name)) as f, f.open() as raster:
                initial, annual = raster.read(13) == 1, raster.read(14) == 1
            with MemoryFile(image.content) as pic, pic.open() as src:
                rgb = src.read().transpose(1, 2, 0)
                assert np.array_equal(rgb[:, :, 3] == 0, ~(initial | annual))
                assert np.all(rgb[initial & annual] == [8, 124, 105, 255])
                assert np.all(rgb[initial & ~annual] == [193, 95, 36, 255])
                assert np.all(rgb[~initial & annual] == [71, 100, 187, 255])
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403
