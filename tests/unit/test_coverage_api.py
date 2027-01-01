"""Public contract for the metropolitan study, including case-level exclusions."""

import csv
import hashlib
import io
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import coverage

BASE = "/v2/coverage/wine"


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
def test_wine_only_on_authenticated_loopback(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wine", "wheat")).status_code == 404
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def test_output_integrity_and_csv(client):
    data = client.get(BASE).json()
    assert data == coverage.report()
    response = client.get(BASE + "/export")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert (
        f"orbitrisk-coverage-wine-{data['version'][:10]}.zip"
        in response.headers["content-disposition"]
    )
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.testzip() is None
        assert data == json.loads(archive.read("manifest.json"))
        for k, digest in data["files"].items():
            assert hashlib.sha256(archive.read(k)).hexdigest() == digest

        def read(name):
            return list(csv.DictReader(io.StringIO(archive.read(name + ".csv").decode())))

        predictions = read("predictions")
        assert len(predictions) == 480
        assert len({(r["department"], r["year"]) for r in predictions}) == 480
        assert {"01", "2A", "2B"} <= {r["department"] for r in predictions}
        assert sum(bool(r["p_full"]) for r in predictions) == 364
        assert all(bool(r["reason"]) != bool(r["p_full"]) for r in predictions)
        assert all(
            r["pilot"] == "True" and int(r["year"]) > 2021 for r in predictions if r["p_blend"]
        )
        assert len(read("stations")) == 504
        scores = read("scores")
        assert len(scores) == 210
        full = next(
            r
            for r in scores
            if r["scope"] == "national" and r["year"] == "all" and r["method"] == "full"
        )
        assert int(full["n"]) == sum(bool(r["p_full"] and r["actual"]) for r in predictions)
        assert int(full["unverified_alerts"]) == 1
        assert int(full["station_years"]) == 131
        assert int(full["tp_station_years"]) == 2


def test_geojson_covers_each_prediction_and_station_observation():
    from shapely.geometry import Point, shape

    with ZipFile(io.BytesIO(coverage.bundle())) as z:

        def features(layer):
            data = json.loads(z.read(layer + ".geojson"))
            assert data["type"] == "FeatureCollection"
            return data["features"]

        boundaries = features("boundaries")
        assert len(boundaries) == 96
        polygons = {f["id"]: shape(f["geometry"]) for f in boundaries}
        assert all(g.is_valid and not g.is_empty for g in polygons.values())
        cases = features("predictions")
        assert len(cases) == len({f["id"] for f in cases}) == 480
        for f, r in zip(cases, coverage.predictions(coverage.report()), strict=True):
            code = r["department"]
            assert f["id"] == f"{code}-{r['year']}" and f["properties"] == r
            g = shape(f["geometry"])
            assert g == polygons[code] and g.contains(Point(r["lon"], r["lat"]))
        weather = features("stations")
        assert len(weather) == len({f["id"] for f in weather}) == 504
        records = json.loads(z.read("weather.json"))
        for f in weather:
            w = records[f["id"]]
            assert shape(f["geometry"]) == Point(w["lon"], w["lat"])
            assert f["properties"]["may_temp_c"] == w["months"][-1]["temp_c"]
            assert f["properties"]["rain_mm"] == w["rain_mm"]
