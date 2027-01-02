"""Protect the packaged observations, the common cohort and the numerical map export."""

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
from replay_assertions import assert_forest_probability

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import parcel_scenes as scenes
from orbitrisk.catalog.parcel_sites import SITES, YEARS
from orbitrisk.timeseries import parcel_backtest

BASE = "/v2/atlas/parcel-"
HEADERS = {"X-API-Key": "dev-orbitrisk-key"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(
        app, base_url="http://localhost", client=("127.0.0.1", 12345), headers=HEADERS
    )


@pytest.mark.parametrize("route", ["scenes", "image", "scenes.zip"])
def test_local_only_and_query_validation(route, client, monkeypatch):
    path = BASE + route
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path, params={"crop": "orange"}).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def test_preview_is_an_actual_dated_grid(client):
    params = dict(crop="wheat", department="28", year=2025)
    url = BASE + "image"
    for patch in [dict(department="../"), dict(year=2017), dict(year=2026)]:
        assert client.get(url, params=params | patch).status_code == 422
    assert client.get(url, params=params | {"department": "99"}).status_code == 404
    response = client.get(url, params=params).raise_for_status()
    assert response.headers["content-type"] == "image/png"
    with MemoryFile(response.content) as mem, mem.open() as image:
        assert image.shape == (256, 256) and image.count == 3
        assert np.unique(image.read(2)).size > 40
    r = client.get(BASE + "scenes").raise_for_status().json()
    site = next(t for t in r["sites"] if t["department"] == "28")
    row = site["scenes"][-1]
    assert row["year"] == 2025 and row["eligible"]
    assert row["crop_ndvi"] == pytest.approx(0.853477)
    assert row["ndvi"] == pytest.approx(0.66189)
    assert row["total"] == 18665
    assert not site["scenes"][-2]["eligible"]


@pytest.mark.parametrize("crop", ["wine", "wheat", "maize", "potato", "carrot"])
def test_manifest_and_all_published_samples(crop):
    r = scenes.report(crop)
    assert r["years"] == list(YEARS)
    assert r["policy"]["verified_historical_availability"] is False
    assert (r["backtest"] is None) == (crop not in ("wine", "wheat"))
    with ZipFile(scenes.SNAPSHOT) as z:
        assert r["version"] == hashlib.sha256(z.read(crop + ".json")).hexdigest()
        assert r["sources_sha256"] == hashlib.sha256(z.read("sources.json")).hexdigest()
        sources = json.loads(z.read("sources.json"))["scenes"]
        assert len(sources) == len(SITES) * len(YEARS)
        for site in r["sites"]:
            assert [s["year"] for s in site["scenes"]] == list(YEARS)
            for s in site["scenes"]:
                assert s["date"].startswith(f"{s['year']}-05-")
                key = s["image_key"]
                assert sources[key]["rpg"]["year"] == s["year"]
                pixels = scenes._grid(z, s)
                mask = np.unpackbits(
                    np.frombuffer(z.read(crop + "/" + key), dtype="uint8")
                ).reshape(pixels.shape)
                valid = (pixels != 255) & (mask != 0)
                assert valid.sum() == s["pixels"] == sum(p["pixels"] for p in s["parcels"])
                assert mask.sum() == s["total"] == sum(p["total"] for p in s["parcels"])
                if s["pixels"]:
                    assert abs(pixels[valid].mean() / 100 - 1 - s["crop_ndvi"]) < 0.005001
                    total = sum(p["pixels"] * (p["ndvi"] or 0) for p in s["parcels"])
                    assert total / s["pixels"] == pytest.approx(s["crop_ndvi"], abs=1.1e-6)
                else:
                    assert s["crop_ndvi"] is None and not s["eligible"]


def test_local_download_preserves_crop_mask_and_georeferencing(client):
    path = BASE + "scenes.zip"
    payload = client.get(path, params={"crop": "carrot"}).raise_for_status()
    assert payload.headers["content-type"] == "application/zip"
    with ZipFile(io.BytesIO(payload.content)) as z:
        assert z.testzip() is None
        report = json.loads(z.read("manifest.json"))
        assert report == scenes.report("carrot")
        assert "predictions.csv" not in z.namelist()
        fields = list(csv.DictReader(io.StringIO(z.read("parcels.csv").decode())))
        assert len(fields) == sum(len(s["parcels"]) for t in report["sites"] for s in t["scenes"])
        first = next(s for t in report["sites"] for s in t["scenes"] if s["eligible"])
        with MemoryFile(z.read(f"rasters/{first['image_key']}.tif")) as mem, mem.open() as src:
            assert src.crs.to_epsg() == first["crs"]
            assert src.transform == Affine(*first["transform"])
            assert src.nodata == 255 and src.scales == (0.01, 1) and src.offsets == (-1, 0)
            assert src.read(2).sum() == first["total"]
            assert ((src.read(1) != 255) & (src.read(2) == 1)).sum() == first["pixels"]


@pytest.mark.parametrize("crop", ["wheat", "wine"])
def test_real_hindcasts_can_be_recomputed_offline(crop):
    pytest.importorskip("sklearn")
    report = scenes.report(crop)
    original = report["backtest"]
    new = parcel_backtest.run(crop, report["sites"])
    assert new["n"] == original["n"]
    for a, b in zip(new["folds"], original["folds"], strict=True):
        assert a["train_ids"] == b["train_ids"] and a["test_ids"] == b["test_ids"]
        assert a["last_year"] <= a["year"] - 2
        assert a["models"].keys() == b["models"].keys()
        for name, fit in a["models"].items():
            for field in ("train_sha256", "test_x_sha256", "outside_n"):
                assert fit[field] == b["models"][name][field]
    methods = {"weather", "department_ndvi", "local", "crop"}
    for row, archived in zip(new["rows"], original["rows"], strict=True):
        assert row.keys() == archived.keys()
        for key in archived.keys() - methods:
            assert row[key] == archived[key]
        for key in methods:
            assert_forest_probability(row[key], archived[key])
