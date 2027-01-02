"""Authenticated local access and correspondence between the views and exports."""

import hashlib
import io
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import climate_shift, crop_robustness, harvest, parcel_change

BASE = "/v2/observatory/"
PATHS = (
    "climate",
    "earth",
    "land",
    "preharvest",
    "international/wheat",
    "international/rice",
    "yields/wheat",
    "yields/wine",
    "parcels/carrot",
    "reliability/wine",
)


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


@pytest.mark.parametrize("route", PATHS)
@pytest.mark.parametrize("suffix", ["", "/export"])
def test_observatory_requires_authentication_and_local_session(client, monkeypatch, route, suffix):
    path = BASE + route + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize("suffix", ["", "/export"])
def test_rejects_bad_route_or_unknown_crop(client, suffix):
    for route in (
        "unknown/wine",
        "climate/wine",
        "parcels/other",
        "reliability/other",
        "yields/other",
        "international/wine",
        "parcels/rice",
    ):
        assert client.get(BASE + route + suffix).status_code == 422


def _check_json(client, route, expected):
    compressed = client.get(BASE + route, headers={"Accept-Encoding": "br, GZip"})
    assert compressed.status_code == 200 and compressed.json() == expected
    assert compressed.headers["content-encoding"] == "gzip"
    assert compressed.headers["content-type"] == "application/json"
    assert compressed.headers["vary"] == "Accept-Encoding"
    assert compressed.headers["cache-control"] == "no-store"
    raw = client.get(BASE + route, headers={"Accept-Encoding": "identity"})
    assert raw.content == compressed.content and "content-encoding" not in raw.headers
    refused = client.get(BASE + route, headers={"Accept-Encoding": "gzip;q=0"})
    assert "content-encoding" not in refused.headers


def test_climate_response_includes_annual_trajectories(client):
    _check_json(client, "climate", climate_shift.report())


@pytest.mark.parametrize("crop", harvest.LABELS)
def test_view_and_crop_do_not_share_cached_responses(client, crop):
    _check_json(client, "parcels/" + crop, parcel_change.report(crop))
    _check_json(client, "reliability/" + crop, crop_robustness.report(crop))


@pytest.mark.parametrize("route", PATHS)
def test_download_matches_visible_edition(client, route):
    data = client.get(BASE + route).json()
    response = client.get(BASE + route + "/export")
    name = f"orbitrisk-{route.replace('/', '-')}-{data['version'][:10]}.zip"
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == f'attachment; filename="{name}"'
    assert response.headers["cache-control"] == "no-store"
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert json.loads(archive.read("manifest.json")) == data
        hashes = json.loads(archive.read("sha256.json"))
        assert set(hashes) == set(archive.namelist()) - {"sha256.json"}
        for k, expected in hashes.items():
            assert hashlib.sha256(archive.read(k)).hexdigest() == expected
