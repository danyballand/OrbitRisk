import csv
import gzip
import io
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from orbitrisk.api import auth
from orbitrisk.api import world as api
from orbitrisk.api.main import app
from orbitrisk.catalog import world_imagery, world_weather
from orbitrisk.timeseries import world

JOB = "/v2/world/job"
REPORTS = "/v2/world/reports"
SITES = [
    dict(name="Champ, nord", lat=11, lon=3),
    dict(name="Côte", lat=12, lon=4),
    dict(name="Vallée", lat=13, lon=5),
]
QUERY = dict(sites=SITES, start=2017, end=2020, month=7)


def weather(lat, lon, start, end, progress):
    years = range(start, end + 1)
    return dict(
        source="weather",
        url="https://example.org/data",
        sha256="a" * 64,
        annual=[dict(year=y, temp=lat, rain=800, hot=42, soil=0.4) for y in years],
        monthly=[
            dict(year=y, month=m, temp=lat + m, rain=10 * m, hot=0, soil=0.6)
            for y in years
            for m in (7, 8)
        ],
    )


def scene(lat, lon, year, month, progress):
    if lat == 13 and year == 2019:
        raise ValueError("Cloud cover")
    return dict(date=f"{year}-{month:02d}-10", ndvi=0.5, ndmi=0, coverage=0.7)


@pytest.fixture
def providers(monkeypatch, tmp_path):
    monkeypatch.setattr(world, "ROOT", tmp_path)
    monkeypatch.setattr(world_weather, "weather", Mock(side_effect=weather))
    monkeypatch.setattr(world_imagery, "scene", Mock(side_effect=scene))
    return world_weather.weather, world_imagery.scene


@pytest.fixture
def client(monkeypatch, providers):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    monkeypatch.setattr(api, "job", {})
    monkeypatch.setattr(api, "Thread", Mock())
    return TestClient(
        app,
        base_url="http://localhost",
        client=("127.0.0.1", 12345),
        headers={"X-API-Key": "dev-orbitrisk-key"},
    )


def test_local_only_single_worker_and_cancellation(client, providers, monkeypatch):
    assert TestClient(app).get(JOB).status_code == 401
    assert client.get(JOB, headers={"host": "example.org"}).status_code == 403
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(JOB).status_code == 403
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    assert client.post(JOB, json=QUERY | dict(month=13)).status_code == 422
    started = client.post(JOB, json=QUERY)
    assert started.status_code == 202
    assert started.json()["total"] == 12
    assert client.post(JOB, json=QUERY).status_code == 409
    assert client.delete(f"{JOB}/stale").status_code == 409
    assert client.delete(f"{JOB}/{started.json()['id']}").json()["stopping"]
    api.process(world.Study(**QUERY))
    assert client.get(JOB).json()["state"] == "cancelled"
    assert client.get(REPORTS).json() == []
    assert all(not provider.called for provider in providers)


def test_history_and_real_analogue_roundtrip(client, providers):
    client.post(JOB, json=QUERY)
    api.process(world.Study(**QUERY))
    job = client.get(JOB).json()
    assert job["state"] == "finished"
    assert job["step"] == job["total"] == 12
    assert providers[0].call_count == 3 and providers[1].call_count == 9
    assert all(call.args[2] >= 2018 and call.args[3] == 7 for call in providers[1].call_args_list)
    (summary,) = client.get(REPORTS).json()
    assert summary["id"] == job["report"] and summary["scenes"] == 8
    url = f"{REPORTS}/{job['report']}"
    report = client.get(url).json()
    assert client.get(f"{REPORTS}/missing").status_code == 404
    assert report["query"] == QUERY
    assert report["sites"][0]["weather"]["sha256"] == "a" * 64
    assert "scene" not in report["sites"][0]["years"][0]
    assert "scene_error" in report["sites"][2]["years"][2]

    annual, mixed = report["annual"], report["mixed"]
    assert annual["count"] == 12 and mixed["count"] == 8
    assert annual["model"]["period"] == dict(start=2017, end=2020)
    assert mixed["model"]["period"] == dict(start=2020, end=2020)
    assert mixed["included"] == ["S1", "S2", "S3"]
    records = list(csv.DictReader(io.StringIO(mixed["csv_data"])))
    assert len(records) == 9 and all(r["year"] != "2017" for r in records)
    gap = next(r for r in records if r["id"] == "S3" and r["year"] == "2019")
    assert gap["ndvi_m07"] == gap["ndmi_m07"] == ""
    assert float(gap["rain_m07 [mm]"]) == 70

    def rank(data):
        body = dict(csv_data=data["csv_data"], model=data["model"])
        response = client.post("/v2/analogues", json=body)
        assert response.status_code == 200
        assert len(response.json()["rows"]) == 2
        return response.json()["targets"]

    assert rank(annual)["temp"] == [11, 11]
    targets = rank(mixed)
    assert targets["temp_m07"] == [18, 18]
    assert targets["ndmi_m07"] == targets["hot_m07"] == [0, 0]
    repeated = world.store(world.Study(**QUERY), report["sites"])
    assert repeated == job["report"]
    assert len(client.get(REPORTS).json()) == 1
    with world.history() as db:
        db.execute("UPDATE studies SET payload=?", (gzip.compress(b"{}"),))
    with pytest.raises(ValueError):
        world.load(job["report"])


def test_window_maximizes_cohort_then_continuity_then_recency():
    coverage = dict(A={2018, 2019, 2021, 2022}, B=set(range(2018, 2023)))
    period, selected = world.comparable_window(coverage)
    assert (period.start, period.end, selected) == (2021, 2022, ["A", "B"])
    period, _ = world.comparable_window(coverage | dict(A={2018, 2019, 2022}))
    assert (period.start, period.end) == (2018, 2019)
    period, selected = world.comparable_window(coverage | dict(C={2018}))
    assert (period.start, period.end, selected) == (2018, 2018, ["A", "B", "C"])
    assert world.comparable_window(dict(A={2020}, B={2021})) is None


def test_weather_only_without_a_comparison(providers):
    query = world.Study(sites=SITES[:1], start=1981, end=1981)
    sites = world.collect(query, Mock())
    assert not providers[1].called
    report = world.load(world.store(query, sites))
    assert "mixed" not in report
    assert report["annual"]["count"] == 1 and not report["annual"]["included"]
    assert not report["annual"].get("model")


@pytest.mark.parametrize("blocked", [0, 1])
def test_quota_only_stops_the_affected_provider(providers, blocked):
    providers[blocked].side_effect = HTTPError("https://example.org", 429, "Quota", {}, None)
    sites = world.collect(world.Study(**QUERY), Mock())
    assert providers[blocked].call_count == 1
    if blocked == 0:
        assert providers[1].call_count == 9
        assert all("Quota" in s["weather_error"] for s in sites)
        assert sites[0]["years"][1]["scene"]["ndvi"] == 0.5
    else:
        assert providers[0].call_count == 3
        assert all("Quota" in y["scene_error"] for s in sites for y in s["years"][1:])
        assert world.dataset(sites, None)["count"] == 12
    assert world.dataset(sites, 7)["count"] == 0


@pytest.mark.parametrize("provider", [0, 1])
def test_provider_cancellation_is_not_a_coverage_gap(providers, provider):
    providers[provider].side_effect = world.Cancelled
    with pytest.raises(world.Cancelled):
        world.collect(world.Study(**QUERY), Mock())


def test_study_validation_and_coordinate_precision():
    def point(**values):
        return SITES[0] | values

    assert world.Point(**point(lat=11.123456)).lat == 11.1235
    for change in (
        dict(start=1980),
        dict(end=2026),
        dict(end=2016),
        dict(end=2017),
        dict(month=0),
        dict(sites=[]),
        dict(sites=[point(lat=-91)]),
        dict(sites=[point(name=" =1+1")]),
        dict(sites=[point(lon=181)]),
        dict(sites=[point(), point(name="Autre", lat=11.00001)]),
        dict(sites=[point(), point(name="CHAMP, NORD", lat=12)]),
        dict(sites=[point(lon=-180), point(name="Autre", lon=180)]),
    ):
        with pytest.raises(ValidationError):
            world.Study.model_validate(QUERY | change)
