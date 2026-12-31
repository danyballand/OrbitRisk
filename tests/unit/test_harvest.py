"""Offline checks for departmental observations, their origins and the local Atlas route."""

import hashlib

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import harvest

URL = "/v2/atlas/harvests"
ROW = dict(
    crop="wheat",
    department="01",
    year=2020,
    area=20,
    production=130,
    url="https://example.org/cereales.csv",
    sha256="a" * 64,
    published="2021-05-01",
    status="final",
)
ROWS = [
    ROW | dict(department="2B", production=0),
    ROW | dict(department="2A", area=0, production=0),
    ROW | dict(year=2021, production=None),
    ROW,
    ROW | dict(crop="wine", url="https://example.org/vins.xls", sha256="b" * 64),
]


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    path = tmp_path / "harvest.json"
    monkeypatch.setattr(harvest, "SNAPSHOT", path)
    harvest.load.cache_clear()
    harvest.write_snapshot(harvest.normalize(ROWS), path)
    yield path
    harvest.load.cache_clear()


@pytest.fixture
def client(monkeypatch, snapshot):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(
        app,
        base_url="http://localhost",
        client=("127.0.0.1", 12345),
        headers={"X-API-Key": "dev-orbitrisk-key"},
    )


def test_deterministic_snapshot_with_shared_provenance(snapshot):
    data, digest = harvest.load()
    raw = snapshot.read_bytes()
    assert digest == hashlib.sha256(raw).hexdigest()
    assert data == harvest.normalize(ROWS[::-1])
    assert len(data.sources) == 2
    assert [(r.crop, r.department, r.year, r.yield_ha) for r in data.records] == [
        ("wheat", "01", 2020, 6.5),
        ("wheat", "01", 2021, None),
        ("wheat", "2A", 2020, None),
        ("wheat", "2B", 2020, 0),
        ("wine", "01", 2020, 6.5),
    ]
    harvest.write_snapshot(harvest.normalize(ROWS[::-1]), snapshot)
    assert snapshot.read_bytes() == raw


def test_reject_duplicate_observations_and_ambiguous_or_missing_provenance():
    with pytest.raises(ValueError):
        harvest.normalize([ROW, ROW | dict(production=140)])
    with pytest.raises(ValueError):
        harvest.normalize([ROW, ROW | dict(year=2019, status="provisional")])
    data = harvest.normalize([ROW]).model_dump()
    with pytest.raises(ValueError):
        harvest.Snapshot.model_validate(data | dict(sources={}))


@pytest.mark.parametrize(
    "change",
    [
        dict(department="1"),
        dict(department="20"),
        dict(department="971"),
        dict(department="2a"),
        dict(year="2020"),
        dict(area=float("nan")),
        dict(production=float("inf")),
        dict(production=-1),
        dict(production="s"),
        dict(url="http://example.org"),
        dict(sha256="invalid"),
        dict(published="2021-02-29"),
        dict(status="estimated"),
    ],
)
def test_invalid_observations_and_sources(change):
    with pytest.raises(ValueError):
        harvest.normalize([ROW | change])


def test_harvest_api_filters_records_sources_and_units(client, snapshot):
    response = client.get(URL, params={"crop": "wheat", "department": "01"})
    assert response.status_code == 200
    data = response.json()
    assert data["version"] == hashlib.sha256(snapshot.read_bytes()).hexdigest()
    assert data["units"] == {"area": "ha", "production": "t", "yield_ha": "t/ha"}
    assert data["url"] == harvest.AGRESTE
    first, secret = data["records"]
    assert first["department"] == "01" and first["yield_ha"] == 6.5
    assert secret["production"] is None and secret["yield_ha"] is None
    assert data["sources"] == {
        first["source"]: {key: ROW[key] for key in ("url", "published", "sha256", "status")}
    }
    wine = client.get(URL, params={"crop": "wine"}).json()
    assert wine["url"] == harvest.CUSTOMS
    assert wine["units"] == {"area": "ha", "production": "hl", "yield_ha": "hl/ha"}
    assert wine["version"] == data["version"]
    assert len(wine["records"]) == 1
    empty = client.get(URL, params={"crop": "wine", "department": "2B"}).json()
    assert not empty["records"] and not empty["sources"]


def test_harvest_api_access_and_validation(client, monkeypatch):
    url = URL + "?crop=wine"
    assert TestClient(app).get(url).status_code == 401
    assert client.get(url, headers={"host": "example.org"}).status_code == 403
    assert client.get(URL).status_code == 422
    assert client.get(URL + "?crop=unknown").status_code == 422
    assert client.get(url + "&department=20").status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(url).status_code == 403


def test_harvest_api_unreadable_snapshot(client, snapshot):
    snapshot.write_text("invalid json", encoding="utf-8")
    assert client.get(URL + "?crop=wine").status_code == 500
    snapshot.unlink()
    assert client.get(URL + "?crop=wine").status_code == 500


def test_published_snapshot_covers_five_crops():
    data, _ = harvest.load()
    crops = {r.crop for r in data.records}
    assert crops == {"wine", "wheat", "maize", "potato", "carrot"}
    for crop in crops:
        years = {r.year for r in data.records if r.crop == crop and r.yield_ha is not None}
        assert set(range(2010, 2026)) <= years, crop


def test_published_snapshot_gironde_and_alsace():
    gironde = harvest.series("wine", "33")
    vintage = next(r for r in gironde["records"] if r["year"] == 2025)
    assert vintage["area"] == pytest.approx(91264.3957, abs=1e-4)
    assert vintage["production"] == pytest.approx(3189493.35, abs=0.01)
    assert vintage["yield_ha"] == pytest.approx(3189493.35 / 91264.3957)
    assert gironde["sources"][vintage["source"]]["published"] == "2026-06-22"
    # Agreste COP 14 + 15, irrigated and rainfed maize, quintals converted to tonnes.
    maize = next(r for r in harvest.series("maize", "33")["records"] if r["year"] == 2025)
    assert maize["area"] == 12140 + 8270
    assert maize["production"] == (1396100 + 578900) / 10
    assert maize["yield_ha"] == pytest.approx(197500 / 20410)
    for department in ("67", "68"):
        # In 2020 Customs reported a joint volume, not departmental values.
        assert 2020 not in {r["year"] for r in harvest.series("wine", department)["records"]}
