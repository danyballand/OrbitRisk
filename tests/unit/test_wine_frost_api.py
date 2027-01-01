"""Reconcile georeferenced exports, parcel cell statistics and dated predictions."""

import csv
import gzip
import hashlib
import io
import json
from base64 import b64decode
from statistics import mean
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.features import rasterize
from rasterio.io import MemoryFile
from rasterio.warp import transform_geom

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import wine_frost
from orbitrisk.timeseries import frost_backtest

BASE = "/v2/wine-frost/wine"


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


@pytest.mark.parametrize("suffix", ["", "/export"])
def test_wine_frost_local_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get("/v2/wine-frost/maize" + suffix).status_code == 404
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def test_both_encodings_and_actual_statistics(client):
    response = client.get(BASE, headers={"Accept-Encoding": "gzip, deflate"})
    plain = client.get(BASE, headers={"Accept-Encoding": "identity"})
    assert plain.content == response.content
    assert "content-encoding" not in plain.headers
    assert response.headers["content-encoding"] == "gzip"
    assert response.headers["vary"] == "Accept-Encoding"
    assert len(gzip.compress(plain.content, compresslevel=1)) < len(plain.content) / 2
    data = response.json()
    assert data == wine_frost.report()
    s = data["summary"]
    assert (s["seasons"], s["with_frost"], s["episodes"], s["matched_episodes"]) == (
        80,
        41,
        102,
        38,
    )
    assert (s["matched_seasons"], s["timely_seasons"], s["pairs"], s["parcels"]) == (
        21,
        4,
        55,
        1998,
    )
    assert s["dated"]["n"] == 1 and s["retrospective"]["n"] == 2
    for site in data["sites"]:
        for r in site["seasons"]:
            for event in r["episodes"]:
                for p in event["pairs"]:
                    assert p["before"]["date"] < event["start"] <= event["end"] < p["after"]["date"]
                    assert p["timely"] == (p["available"] < f"{r['year']}-08-01")
                    assert p["available"] == max(
                        p["before"]["available"], p["after"]["available"], r["weather_available"]
                    )
                    for control in p["controls"]:
                        assert control["year"] != r["year"]
                        for k in ("ndvi", "ndmi"):
                            m = control[k]
                            assert m["event"] - m["reference"] == pytest.approx(
                                m["contrast"], abs=1.1e-6
                            )


def _rows(z, name):
    return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))


def test_archive_reconstructs_indices_masks_and_parcels(client):
    data = wine_frost.report()
    response = client.get(BASE + "/export")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert data["version"][:10] in response.headers["content-disposition"]
    with ZipFile(io.BytesIO(response.content)) as z:
        assert json.loads(z.read("manifest.json")) == data
        for key, digest in data["files"].items():
            assert hashlib.sha256(z.read(key)).hexdigest() == digest
        geo = json.loads(z.read("parcel_cells.geojson"))["features"]
        footprints = {f["id"]: f["geometry"] for f in geo}
        parcels = _rows(z, "parcels")
        assert len(geo) == len(parcels) == 1998
        assert {f["id"] for f in geo} == {p["pair"] + "_" + p["parcel_id"] for p in parcels}
        assert len(_rows(z, "controls")) == 59
        assert len(_rows(z, "episodes")) == 102
        pairs = {
            wine_frost._key(p): p
            for s in data["sites"]
            for r in s["seasons"]
            for p in frost_backtest.unique(r)
        }
        assert len(pairs) == len(_rows(z, "pairs")) == 55
        for key, p in pairs.items():
            with MemoryFile(z.read(f"rasters/{key}.tif")) as mem, mem.open() as ds:
                assert ds.crs.to_epsg() == p["crs"] and tuple(ds.transform)[:6] == tuple(
                    p["transform"]
                )
                assert ds.scales == (0.01,) * 6 + (1.0,)
                assert ds.nodata == -32768
                values = ds.read()
                # The geographic footprints must return to exactly the selected UTM cells.
                shapes = [
                    (
                        transform_geom("EPSG:4326", ds.crs, footprints[key + "_" + parcel["id"]]),
                        parcel["label"],
                    )
                    for parcel in p["parcels"]
                ]
                restored = np.zeros(ds.shape, dtype=np.uint16)
                if shapes:
                    rasterize(shapes, out=restored, transform=ds.transform)
                assert np.array_equal(restored, np.maximum(values[6], 0))
            clear = values[0] != -32768
            assert clear.sum() == p["matched"]
            labels = np.frombuffer(b64decode(p["grid"]["labels"]), dtype="<u2").reshape(128, 128)
            assert np.array_equal(values[6, clear], labels[clear])
            for i, k in enumerate(("ndvi", "ndmi")):
                before, after, delta = values[i * 3 : i * 3 + 3]
                assert np.array_equal(after[clear] - before[clear], delta[clear])
                assert p[k]["delta"] == pytest.approx(delta[clear].mean() / 100, abs=5.1e-7)
                for parcel in p["parcels"]:
                    cell = clear & (labels == parcel["label"])
                    assert int(cell.sum()) == parcel["matched"] >= 5
                    assert parcel[k]["delta"] == pytest.approx(delta[cell].mean() / 100, abs=5.1e-7)


def test_no_outcome_leakage_and_no_control_data_in_features():
    with ZipFile(wine_frost.SNAPSHOT) as z:
        fits = json.loads(z.read("fits.json"))
    for f in fits:
        cutoff = f["as_of"]
        assert len(f["train"]) == f["train_n"]
        for r in f["train"]:
            assert r["region"] != f["region"]
            assert r["year"] <= int(cutoff[:4]) - 2 and r["label_available"] < cutoff
            assert r["y"] in (0, 1)
        for r in f["test"]:
            assert r["region"] == f["region"] and "y" not in r and "actual" not in r
        for r in f["test"] + f["train"]:
            assert r["weather_available"] < cutoff
            assert set(r["x"]) == set(frost_backtest.MODELS["imagery"])
            assert len(r["pairs"]) == len(set(map(tuple, r["pairs"])))
            if f["panel"] == "dated":
                assert r["available"] < cutoff
        if not f["reason"]:
            assert len(f["train"]) >= 10 and len({r["year"] for r in f["train"]}) >= 2
    data = wine_frost.report()
    for panel in frost_backtest.PANELS:
        rows = [
            r
            for s in data["sites"]
            for r in s["seasons"]
            if r["predictions"][panel]["imagery"] is not None
        ]
        assert len({(r["year"], r["change_pct"]) for r in rows}) == len(rows)
        for m in frost_backtest.MODELS:
            assert mean(
                (r["predictions"][panel][m] - r["actual"]) ** 2 for r in rows
            ) == pytest.approx(data["summary"][panel]["brier_" + m])


def test_modified_calendar_blocks_download(monkeypatch):
    data = wine_frost.report()
    monkeypatch.setattr(wine_frost, "report", lambda: data | dict(calendar_sha256="changed"))
    with pytest.raises(ValueError, match="Édition"):
        wine_frost.bundle()
