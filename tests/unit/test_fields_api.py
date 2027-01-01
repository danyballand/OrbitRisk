"""Access controls, mask fidelity and paired measurements in the offline field exports."""

import csv
import hashlib
import io
import json
from typing import get_args
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import fields, harvest

IMAGE = "/v2/fields/wheat/image/28/2025/5/1"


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


@pytest.mark.parametrize("suffix", ["", "/export", "/image/28/2025/5/1/ndvi/crop.png"])
def test_fields_local_and_authenticated(client, monkeypatch, suffix):
    path = "/v2/fields/wheat" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    path = tmp_path / "fields.zip"
    monkeypatch.setattr(fields, "SNAPSHOT", path)
    fields.report.cache_clear()
    yield path
    fields.report.cache_clear()


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _fixture(path, *, tampered=None, empty=False):
    """Single-year archive with a single real slot and gaps on both sides."""
    grid = np.full((2, 128, 128), 140, dtype=np.uint8)
    grid[1] = 80
    grid[:, 0, 0] = 254
    mask = np.zeros((128, 128), dtype=bool)
    if not empty:
        mask[:5, :6] = True
    raw = {
        "indices": grid.tobytes(),
        "mask": np.packbits(mask).tobytes(),
        "wheat/sources.json": b"{}",
        "wheat/folds.json": b"[]",
    }
    months = []
    for month in range(3, 7):
        shots = []
        for half in (1, 2):
            present = (month, half) == (5, 1)
            shots.append(
                dict(
                    half=half,
                    date="2025-05-09" if present else None,
                    scene_id="SCENE" if present else None,
                    key="indices" if present else None,
                    sha256=_digest(raw["indices"]) if present else None,
                    paired=present and not empty,
                    zone=dict(status="ok" if present else "missing"),
                    crop=dict(status=("no_crop" if empty else "ok") if present else "missing"),
                )
            )
        valid = month == 5 and not empty
        values = dict(ndvi=0.4 if valid else None, ndmi=-0.2 if valid else None)
        result = dict(
            actual=1,
            change_pct=-11.0,
            frequency=0.23,
            train_n=40,
            last_year=2023,
            predictions=dict(weather=0.5, modis=0.49, zone=0, crop=0.72),
        )
        months.append(
            dict(
                month=month,
                shots=shots,
                count=int(valid),
                zone=values,
                crop=values,
                forecast=result if valid else None,
                reason=None if valid else "Absence",
            )
        )
    year = dict(
        year=2025,
        crs=32631,
        transform=[20, 0, 391200, 0, -20, 5342400],
        mask_key="mask",
        mask_sha256=_digest(raw["mask"]),
        pixels=int(mask.sum()),
        parcels=int(not empty),
        months=months,
    )
    data = dict(
        crop="wheat",
        schema=1,
        note="Test",
        methods=dict(weather=["rain_mm"], modis=["ndvi"], zone=["zone_ndvi"], crop=["crop_ndvi"]),
        regions={"24": "Centre-Val de Loire"},
        files={name: _digest(raw[f"wheat/{name}"]) for name in ("sources.json", "folds.json")},
        sites=[dict(code="28", name="Villars", region="24", seasons=[year])],
        summary=[],
    )
    with ZipFile(path, "w") as archive:
        archive.writestr("wheat.json", json.dumps(data))
        for key, body in raw.items():
            archive.writestr(key, b"modified" if tampered == key else body)
    return mask, grid, year


@pytest.mark.parametrize("member", ["wheat/folds.json", "wheat/sources.json", "mask", "indices"])
def test_untrusted_audit_or_raster_rejected(snapshot, member):
    _fixture(snapshot, tampered=member)
    with pytest.raises(ValueError, match=member):
        fields.bundle("wheat")


@pytest.mark.parametrize("crop,schema", [("wine", 1), ("wheat", 2)])
def test_bad_version_or_crop(snapshot, crop, schema):
    with ZipFile(snapshot, "w") as archive:
        archive.writestr("wheat.json", json.dumps(dict(crop=crop, schema=schema)))
    with pytest.raises(ValueError, match="incompatible"):
        fields.report("wheat")


def _png(client, path):
    image = client.get(path).raise_for_status()
    assert image.headers["content-type"] == "image/png"
    with MemoryFile(image.content) as mem, mem.open() as img:
        assert img.shape == (128, 128) and img.count == 4
        return img.read()


@pytest.mark.parametrize("empty", [False, True])
def test_previews_apply_the_same_year_mask_without_hiding_invalid_pixels(snapshot, client, empty):
    mask, _, _ = _fixture(snapshot, empty=empty)
    for index in ("ndvi", "ndmi"):
        zone = _png(client, f"{IMAGE}/{index}/zone.png")
        crop = _png(client, f"{IMAGE}/{index}/crop.png")
        assert np.all(zone[3] == 255)
        assert np.array_equal(crop[3] > 0, mask)
        assert np.array_equal(crop[:, mask], zone[:, mask])
        assert zone[:, 0, 0].tolist() == [165, 177, 189, 255]
    assert client.get(IMAGE.replace("/5/1", "/5/2") + "/ndmi/crop.png").status_code == 404
    assert client.get(IMAGE + "/ndmi/unknown.png").status_code == 422
    assert client.get(IMAGE + "/scl/zone.png").status_code == 422
    assert client.get(IMAGE.replace("/5/1", "/7/1") + "/ndvi/zone.png").status_code == 422


def _csv(archive, name):
    return list(csv.DictReader(io.StringIO(archive.read(name).decode())))


def test_archive_keeps_missing_slots_georeferencing_and_alert_threshold(client, snapshot):
    mask, grid, year = _fixture(snapshot)
    path = "/v2/fields/wheat"
    data = client.get(path).raise_for_status().json()
    response = client.get(path + "/export").raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "no-store"
    name = f"orbitrisk-fields-wheat-{data['version'][:10]}.zip"
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert json.loads(archive.read("manifest.json")) == data
        for key, expected in data["files"].items():
            assert _digest(archive.read(key)) == expected
        assert len(_csv(archive, "observations.csv")) == 8
        assert len(_csv(archive, "months.csv")) == 4
        predictions = _csv(archive, "predictions.csv")
        assert len(predictions) == 4
        assert predictions[0]["reason"] == "Absence"
        assert predictions[0]["alert_modis"] == predictions[0]["p_modis"] == ""
        row = predictions[2]
        assert row["observed_month"] == "5" and row["forecast_month"] == "7"
        assert row["alert_weather"] == row["alert_crop"] == "True"
        assert row["alert_modis"] == row["alert_zone"] == "False"
        assert row["p_zone"] == "0" and row["reason"] == ""
        with MemoryFile(archive.read("rasters/28-2025.tif")) as mem, mem.open() as img:
            assert img.count == 17 and img.crs.to_epsg() == year["crs"]
            assert img.transform == Affine(*year["transform"])
            assert img.scales == (0.01,) * 16 + (1.0,) and img.offsets == (-1.0,) * 16 + (0.0,)
            assert img.nodata == 255
            assert np.all(img.read(1) == 255) and np.all(img.read(11) == 255)
            assert img.tags(9)["scene_id"] == "SCENE" and img.descriptions[9] == "NDMI 2025-05-09"
            assert np.array_equal(img.read([9, 10]), np.where(grid == 254, 255, grid))
            assert np.array_equal(img.read(17), mask)


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_published_tables_cover_all_cases_including_missing_forecasts(crop):
    data = fields.report(crop)
    with ZipFile(fields.SNAPSHOT) as origin:
        assert _digest(origin.read(crop + ".json")) == data["version"]
        for filename, digest in data["files"].items():
            assert _digest(origin.read(f"{crop}/{filename}")) == digest
    months = fields.months(data)
    predictions = fields.predictions(data)
    shots = fields.observations(data)
    assert len(shots) == 2 * len(months) == 2 * len(predictions)
    metrics = fields.scores(data)
    for summary in data["summary"]:
        month = summary["month"]
        rows = [r for r in predictions if r["forecast_month"] == month and r["reason"] is None]
        assert len(rows) == summary["scores"]["n"]
        paired = [s for s in metrics if s["scope"] == "paired" and s["month"] == month]
        assert {s["method"] for s in paired} == {"weather", "modis", "zone", "crop"}
        for t in paired:
            method = t["method"]
            hits = [r for r in rows if r[f"alert_{method}"]]
            assert t["tp"] == sum(r["actual"] for r in hits)
            assert t["fp"] == sum(1 - r["actual"] for r in hits)
            assert t["fn"] == sum(r["actual"] for r in rows) - t["tp"]
            if rows:
                mse = sum((r[f"p_{method}"] - r["actual"]) ** 2 for r in rows) / len(rows)
                assert t["brier"] == pytest.approx(mse)
            else:
                assert t["brier"] is None


def test_villars_geotiff_reproduces_the_same_clear_samples_as_both_previews(client):
    data = fields.report("wheat")
    site = next(s for s in data["sites"] if s["code"] == "28")
    campaign = next(y for y in site["seasons"] if y["year"] == 2025)
    may = next(m for m in campaign["months"] if m["month"] == 5)
    shot = may["shots"][0]
    assert shot["paired"] and shot["date"] == "2025-05-09"
    with ZipFile(fields.SNAPSHOT) as source:
        raster = fields._geotiff(source, campaign)
    with MemoryFile(raster) as buf, buf.open() as img:
        mask = img.read(17) == 1
        assert int(mask.sum()) == campaign["pixels"]
        for pos, index in ((9, "ndvi"), (10, "ndmi")):
            assert img.tags(pos)["scene_id"] == shot["scene_id"]
            zone = _png(client, f"{IMAGE}/{index}/zone.png")
            crop = _png(client, f"{IMAGE}/{index}/crop.png")
            assert np.array_equal(crop[3] > 0, mask)
            assert np.array_equal(crop[:, mask], zone[:, mask])
            band = img.read(pos)
            valid = band != img.nodata
            for scope, keep in (("zone", valid), ("crop", valid & mask)):
                assert int(keep.sum()) == shot[scope]["valid_pixels"]
                value = band[keep].mean() * img.scales[pos - 1] + img.offsets[pos - 1]
                assert value == pytest.approx(shot[scope][index], abs=0.005001)
