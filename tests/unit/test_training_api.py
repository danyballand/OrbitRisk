"""Both training views must enforce the Atlas local-only access policy."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import training as catalog

URL = "/v2/atlas/training"
PARAMS = dict(crop="wheat", target="change_pct", features="weather", as_of=4, test_from=2025)
AUTH = {"X-API-Key": "dev-orbitrisk-key"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345), headers=AUTH)


def test_training_preview_matches_export_from_published_data(client):
    preview = client.get(URL, params=PARAMS)
    assert preview.status_code == 200
    data = preview.json()
    assert data["options"] == PARAMS
    assert data["counts"]["total"] == len(data["rows"])
    assert all(data["counts"][key] > 0 for key in ("train", "validation", "test", "excluded"))
    assert {row["year"] for row in data["rows"] if row["split"] == "test"} == {2025}
    assert {row["year"] for row in data["rows"] if row["split"] == "validation"} == {2024}
    assert {feature["group"] for feature in data["features"]} == {"weather"}

    download = client.get(URL + ".zip", params=PARAMS)
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"
    assert "attachment" in download.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    for key in ("options", "version", "features", "counts"):
        assert manifest[key] == data[key]


@pytest.mark.parametrize("url", [URL, URL + ".zip"])
def test_training_access_and_validation(client, url, monkeypatch):
    assert TestClient(app).get(url, params=PARAMS).status_code == 401
    assert client.get(url, params=PARAMS, headers={"X-API-Key": "wrong"}).status_code == 403
    assert client.get(url, params=PARAMS, headers={"host": "example.org"}).status_code == 403
    remote = TestClient(app, base_url="http://localhost", client=("192.0.2.1", 12345), headers=AUTH)
    assert remote.get(url, params=PARAMS).status_code == 403
    for bad in (
        dict(crop="unknown"),
        dict(target="production"),
        dict(features="harvest"),
        dict(as_of=3),
        dict(as_of=9),
        dict(test_from=2018),
        dict(test_from=2026),
    ):
        assert client.get(url, params=PARAMS | bad).status_code == 422, bad
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(url, params=PARAMS).status_code == 403


@pytest.mark.parametrize("url", [URL, URL + ".zip"])
def test_training_unreadable_inputs_fail_closed(client, url, tmp_path, monkeypatch):
    path = tmp_path / "training.json.gz"
    monkeypatch.setattr(catalog, "SNAPSHOT", path)
    catalog.load.cache_clear()
    for raw in (None, b"broken gzip"):
        if raw is not None:
            path.write_bytes(raw)
        response = client.get(url, params=PARAMS)
        assert response.status_code == 500
        assert str(path) not in response.text
