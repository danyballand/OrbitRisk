"""The local forecasting API uses the same pinned training data as the explorer."""

import io
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import atlas, auth
from orbitrisk.api.main import app
from orbitrisk.timeseries import forecast

URL = "/v2/atlas/forecast"
AUTH = {"X-API-Key": "dev-orbitrisk-key"}
PARAMS = dict(crop="wheat", target="drop_10", features="weather", as_of=7, test_from=2023)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    atlas._experiment.cache_clear()
    yield TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345), headers=AUTH)
    atlas._experiment.cache_clear()


def test_experiment_is_shared_by_map_export_and_scenario(client):
    pytest.importorskip("sklearn")
    data = client.get(URL, params=PARAMS).raise_for_status().json()
    assert data["options"] == PARAMS
    assert data["primary_metric"] == "brier"
    assert all(r["year"] >= 2022 for r in data["rows"])
    response = client.get(URL + ".zip", params=PARAMS).raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    with ZipFile(io.BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        sample = json.loads(archive.read("example.json"))
        assert manifest["version"] == data["version"]
        assert manifest["scores"] == data["scores"]
    row = next(r for r in data["rows"] if r["eligible"])
    body = {**sample, "version": manifest["version"]}

    def simulate(**changes):
        return client.post(URL + "/scenario", params=PARAMS, json=body | changes)

    reply = simulate().raise_for_status().json()
    assert reply["predictions"] == row["predictions"]
    assert reply["outside"] == row["outside"]
    shifted = simulate(x=sample["x"] | {"rain_mm": 4500.0}).raise_for_status().json()
    assert "rain_mm" in shifted["outside"]
    assert shifted["predictions"]["baseline"] == reply["predictions"]["baseline"]
    assert simulate(version="f" * 64).status_code == 409
    for invalid in (
        {"x": {"unknown": 10}},
        {"x": sample["x"] | {"rain_mm": -1}},
        {"x": sample["x"] | {"temp_c": False}},
        {"x": sample["x"] | {"rain_mm": 0, "rain_last_mm": 1}},
        {"department": "20"},
        {"model": "arbitrary"},
    ):
        assert simulate(**invalid).status_code == 422
    assert atlas._experiment.cache_info().misses == 1


@pytest.mark.parametrize("suffix", ["", ".zip", "/scenario"])
def test_forecast_access(client, monkeypatch, suffix):
    method = "POST" if suffix == "/scenario" else "GET"
    assert TestClient(app).request(method, URL + suffix).status_code == 401
    assert client.request(method, URL + suffix, headers={"host": "example.org"}).status_code == 403
    assert client.request(method, URL + suffix, headers={"X-API-Key": "bad"}).status_code == 403
    for bad in (dict(crop="banana"), dict(as_of=10), dict(test_from=2028), dict(file="abc")):
        assert client.request(method, URL + suffix, params=bad).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.request(method, URL + suffix).status_code == 403


@pytest.mark.parametrize(
    "exc,status", [(ImportError, 503), (OSError, 500), (forecast.InsufficientData, 422)]
)
def test_fit_failure_handling(client, monkeypatch, exc, status):
    def fail(_options):
        raise exc("Erreur contrôlée")

    monkeypatch.setattr(forecast, "run", fail)
    response = client.get(URL)
    assert response.status_code == status
    if status != 422:
        assert "Erreur contrôlée" not in response.text
