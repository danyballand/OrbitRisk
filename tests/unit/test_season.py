"""Integrity, georeferencing, calendar and API checks on the real seasonal pilot."""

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
from orbitrisk.catalog import parcel_scenes, season, season_build, season_collect, season_metrics
from orbitrisk.catalog.parcel_sites import YEARS
from orbitrisk.timeseries import season_backtest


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


@pytest.mark.parametrize("suffix", ["", "/export", "/image/28/2025/5/1/ndvi.png"])
def test_season_is_local_and_authenticated(client, monkeypatch, suffix):
    path = "/v2/season/wheat" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "maize")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize("crop,minimum", [("wheat", 1250), ("wine", 625)])
def test_pilot_sites_use_only_area_and_the_published_crop_mask(crop, minimum):
    report = season.report(crop)
    original = parcel_scenes.report(crop)
    with ZipFile(parcel_scenes.SNAPSHOT) as z:
        large = {
            s["department"]
            for s in original["sites"]
            if all(season_metrics.mask(z, r, crop).sum() >= minimum for r in s["scenes"])
        }
    assert large == set(season_collect.PILOTS[crop]) == {site["code"] for site in report["sites"]}
    assert report["policy"]["verified_historical_availability"] is False
    with ZipFile(season.SNAPSHOT) as z:
        raw = z.read(f"{crop}/sources.json")
        assert hashlib.sha256(raw).hexdigest() == report["sources_sha256"]
        meta = json.loads(raw)
        assert meta["parcel_version"] == original["version"]
        used = set()
        for site in report["sites"]:
            assert [r["year"] for r in site["seasons"]] == list(YEARS)
            for s in site["seasons"]:
                assert [r["month"] for r in s["months"]] == list(range(3, 9))
                for row in s["months"]:
                    assert [shot["half"] for shot in row["shots"]] == [1, 2]
                    assert row | season_metrics.monthly(row["shots"]) == row
                    for shot in row["shots"]:
                        assert shot["pixels"] >= minimum
                        if shot["status"] == "missing":
                            assert (
                                shot["date"] is shot["key"] is shot["ndvi"] is shot["ndmi"] is None
                            )
                            continue
                        day = date.fromisoformat(shot["date"])
                        assert day.year == s["year"] and day.month == row["month"]
                        assert (day.day <= 15) == (shot["half"] == 1)
                        assert shot["key"] not in used
                        used.add(shot["key"])
                        source = meta["images"][shot["key"]]
                        assert source["id"] == shot["scene_id"]
                        assert set(source["urls"]) == {"red", "nir", "swir16", "scl"}
                        grids = season._grid(z, shot)
                        assert np.array_equal(grids[0] < 254, grids[1] < 254)
                        assert (grids[0] != 255).sum() == shot["pixels"]
                        assert (grids[0] < 254).sum() == shot["valid_pixels"]
                        if shot["status"] == "ok":
                            assert shot["coverage_pct"] >= 60 and shot["valid_pixels"] >= 25
                            for name, band in zip(("ndvi", "ndmi"), grids, strict=True):
                                actual = band[band < 254].mean() / 100 - 1
                                assert shot[name] == pytest.approx(actual, abs=0.005001)
                        else:
                            assert shot["ndvi"] is shot["ndmi"] is None
        assert used == set(meta["images"])


def test_preview_dated_pixels_and_separate_historical_references(client):
    data = client.get("/v2/season/wheat").raise_for_status().json()
    site = next(s for s in data["sites"] if s["code"] == "28")
    may = [s["months"][2] for s in site["seasons"]]
    row = may[-1]
    assert [s["date"] for s in row["shots"]] == ["2025-05-09", "2025-05-16"]
    assert row["count"] == 2
    assert row["ndvi"] == pytest.approx(0.870928, abs=1e-6)
    assert row["ndmi"] == pytest.approx(0.526467, abs=1e-6)
    assert row["deficit_mm"] == pytest.approx(36.059186)
    for value, delta, count in [
        ("ndmi", "ndmi_delta", "baseline_years"),
        ("deficit_mm", "deficit_delta_mm", "deficit_baseline_years"),
    ]:
        history = [r[value] for r in may[:-1] if r[value] is not None]
        assert row[count] == len(history)
        assert row[delta] == pytest.approx(row[value] - mean(history), abs=1e-6)
        assert may[0][delta] is None
    base = "/v2/season/wheat/image/28/"
    assert client.get(base + "2025/9/1/ndmi.png").status_code == 422
    assert client.get(base + "2025/5/1/scl.png").status_code == 422
    assert client.get(base + "2018/3/1/ndvi.png").status_code == 404
    previews = []
    for index in ("ndvi", "ndmi"):
        response = client.get(base + f"2025/5/1/{index}.png").raise_for_status()
        assert response.headers["content-type"] == "image/png"
        with MemoryFile(response.content) as mem, mem.open() as img:
            assert img.shape == (128, 128) and img.count == 4
            assert np.count_nonzero(img.read(4)) == row["shots"][0]["pixels"]
            previews.append(img.read())
    assert not np.array_equal(*previews)


@pytest.mark.parametrize("crop", ["wheat", "wine"])
def test_downloadable_replay_is_paired_and_matches_map(crop, client):
    report = season.report(crop)
    backtest = report["backtest"]
    assert backtest["n"] > 0
    assert {h["month"] for h in backtest["horizons"]} == {6, 7, 8}
    paired = [[(r["department"], r["year"]) for r in h["rows"]] for h in backtest["horizons"]]
    assert paired[0] == paired[1] == paired[2]
    response = client.get(f"/v2/season/{crop}/export").raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    with ZipFile(io.BytesIO(response.content)) as z:
        assert json.loads(z.read("manifest.json")) == report
        n = len(report["sites"]) * 8
        for filename, count in [
            ("observations", n * 12),
            ("months", n * 6),
            ("predictions", backtest["n"] * 3),
            ("scores", 3 * len(season_backtest.METHODS)),
        ]:
            rows = list(csv.DictReader(io.StringIO(z.read(filename + ".csv").decode())))
            assert len(rows) == count
        site = report["sites"][0]
        s = site["seasons"][-1]
        with MemoryFile(z.read(f"rasters/{site['code']}-2025.tif")) as mem, mem.open() as img:
            assert img.count == 25 and img.crs.to_epsg() == s["crs"]
            assert img.transform == Affine(*s["transform"])
            assert img.scales[0] == 0.01 and img.offsets[1] == -1
            assert img.scales[-1] == 1 and img.offsets[-1] == 0
            shot = s["months"][2]["shots"][0]
            assert img.tags(9)["scene_id"] == shot["scene_id"]
            assert img.read(25).sum() == shot["pixels"]
            assert img.read(10, masked=True).count() == shot["valid_pixels"]


def test_reject_foreign_mask_before_joining_departmental_weather(tmp_path):
    other = parcel_scenes.report("wheat")["sites"][1]
    wrong_site = dict(other, department="28")
    with (
        ZipFile(parcel_scenes.SNAPSHOT) as masks,
        ZipFile(io.BytesIO(), "w") as archive,
        pytest.raises(ValueError, match="département"),
    ):
        season_build._site(archive, masks, {}, tmp_path, "wheat", wrong_site)
