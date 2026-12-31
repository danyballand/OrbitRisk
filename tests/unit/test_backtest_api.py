"""Local access, integrity of cached hindcasts and replay of the paired export."""

import csv
import gzip
import io
import json
from datetime import date
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import harvest_calendar
from orbitrisk.timeseries import backtest, forecast
from orbitrisk.timeseries import backtest_store as store

URL = "/v2/atlas/backtest"
AUTH = {"X-API-Key": "dev-orbitrisk-key"}
PARAMS = dict(crop="wheat", target="drop_10", features="weather", test_from=2025)


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    root = tmp_path / "backtests"
    monkeypatch.setattr(store, "ROOT", root)
    return root


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345), headers=AUTH)


@pytest.mark.parametrize("url", [URL, URL + ".zip"])
def test_routes_require_local_access_api_key_and_valid_options(client, url, cache, monkeypatch):
    assert TestClient(app).get(url).status_code == 401
    assert client.get(url, headers={"X-API-Key": "wrong"}).status_code == 403
    assert client.get(url, headers={"host": "example.org"}).status_code == 403
    remote = TestClient(app, base_url="http://localhost", client=("192.0.2.1", 12345), headers=AUTH)
    assert remote.get(url).status_code == 403
    for bad in (
        dict(target="production"),
        dict(crop="grapes"),
        dict(features="foo"),
        dict(test_from=2018),
        dict(test_from=2026),
        dict(lag=0),
        dict(lag=3),
        dict(holdout="97"),
        dict(dated_only="maybe"),
        dict(as_of=7),
    ):
        assert client.get(url, params=bad).status_code == 422, bad
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(url).status_code == 403
    assert not cache.exists()


@pytest.mark.parametrize(
    "exc,status", [(ImportError, 503), (OSError, 500), (forecast.InsufficientData, 422)]
)
def test_both_routes_surface_unusable_cohorts_and_hide_internal_errors(
    client, monkeypatch, exc, status
):
    monkeypatch.setattr(store, "report", Mock(side_effect=exc("diagnostic")))
    for url in (URL, URL + ".zip"):
        response = client.get(url, params=PARAMS)
        assert response.status_code == status
        assert ("diagnostic" in response.text) == (status == 422)


def test_cache_key_includes_parameters_model_and_input_versions(cache, monkeypatch):
    monkeypatch.setattr(store, "version", lambda package: "fixture")
    monkeypatch.setattr(backtest, "datasets", lambda options: {})
    evaluate = Mock(return_value={"result": 42})
    monkeypatch.setattr(backtest, "evaluate", evaluate)
    options = backtest.Options(**PARAMS)
    initial = store.compute(options)
    assert store.compute(options) == initial and evaluate.call_count == 1
    store.compute(options.model_copy(update={"lag": 1}))
    store.compute(options.model_copy(update={"holdout": "11"}))
    monkeypatch.setattr(store.harvest, "load", lambda: (None, "revised"))
    store.compute(options)
    monkeypatch.setattr(store.environment, "load", lambda: Mock(version="revised"))
    store.compute(options)
    monkeypatch.setattr(forecast, "SCHEMA", forecast.SCHEMA + 1)
    store.compute(options)
    monkeypatch.setattr(store, "version", lambda package: "next")
    store.compute(options)
    assert evaluate.call_count == len(list(cache.glob("*.json.gz"))) == 7


def test_cache_rebuilds_invalid_entries_without_accepting_stale_results(cache, monkeypatch):
    monkeypatch.setattr(store, "version", lambda package: "fixture")
    monkeypatch.setattr(backtest, "datasets", lambda options: {})
    evaluate = Mock(return_value={"result": 42})
    monkeypatch.setattr(backtest, "evaluate", evaluate)
    options = backtest.Options(**PARAMS)
    initial = store.compute(options)
    [path] = cache.iterdir()
    raw = path.read_bytes()
    entry = json.loads(gzip.decompress(raw))
    for broken in (
        raw[:12],
        raw[:10] + b"\x07" + raw[11:],  # Invalid DEFLATE block inside an intact gzip header.
        gzip.compress(json.dumps(entry | {"key": "wrong"}).encode()),
        gzip.compress(json.dumps(entry | {"report": {"result": -1}}).encode()),
    ):
        path.write_bytes(broken)
        evaluate.reset_mock()
        assert store.compute(options) == initial
        assert store.compute(options) == initial and evaluate.call_count == 1
        assert path.read_bytes() == raw
    assert list(cache.iterdir()) == [path]


def table(archive, name):
    return list(csv.DictReader(io.StringIO(archive.read(name).decode())))


@pytest.mark.parametrize(
    "crop,target,holdout,midpoint",
    [("wheat", "drop_10", "all", "2025-07-12"), ("maize", "yield_ha", "11", "2025-10-09")],
)
def test_cold_zip_and_warm_preview_match_published_observations(
    client, cache, monkeypatch, crop, target, holdout, midpoint
):
    pytest.importorskip("sklearn")
    params = PARAMS | dict(crop=crop, target=target, holdout=holdout)
    evaluate = Mock(wraps=backtest.evaluate)
    monkeypatch.setattr(backtest, "evaluate", evaluate)
    first = client.get(URL + ".zip", params=params).raise_for_status()
    data = client.get(URL, params=params).raise_for_status().json()
    second = client.get(URL + ".zip", params=params).raise_for_status()
    assert first.content == second.content
    assert first.headers["content-type"] == "application/zip"
    assert data["version"][:10] in first.headers["content-disposition"]
    assert first.headers["cache-control"] == "no-store"
    assert evaluate.call_count == len(list(cache.glob("*.json.gz"))) == 1
    assert data["options"] == backtest.Options(**params).model_dump()
    assert data["years"] == [2025] and len(data["folds"]) == 5
    assert data["calendar"]["region"] == "11"
    [timing] = data["calendar"]["records"]
    assert timing["date"] == midpoint
    paired = {r["department"] for r in data["horizons"][0]["rows"]}
    assert set(timing["departments"]) == paired.intersection(backtest.REGIONS["11"])
    assert "77" in timing["departments"]
    assert timing["days"]["8"] == (-20 if crop == "wheat" else 69)
    # Calendar metadata is attached after evaluation, outside the cached fit.
    monkeypatch.setattr(harvest_calendar, "calendar", lambda crop: None)
    untimed = client.get(URL, params=params).raise_for_status().json()
    assert untimed["calendar"] is None and untimed["version"] != data["version"]
    assert untimed["horizons"] == data["horizons"] and evaluate.call_count == 1
    with ZipFile(io.BytesIO(first.content)) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        for key in (
            "version",
            "options",
            "calendar",
            "counts",
            "environment_sha256",
            "harvest_sha256",
        ):
            assert manifest[key] == data[key]
        assert manifest["horizons"] == [
            {k: v for k, v in h.items() if k != "rows"} for h in data["horizons"]
        ]
        assert set(json.loads(archive.read("sources.json"))) == {"boundaries", "weather", "harvest"}
        expected = {(r["id"], r["as_of"]): r for h in data["horizons"] for r in h["rows"]}
        predictions = table(archive, "predictions.csv")
        assert len(predictions) == len(expected) == data["counts"]["paired"] * 5
        for row in predictions:
            ref = expected.pop((row["id"], row["as_of"]))
            assert float(row["actual"]) == ref["actual"]
            assert {k: float(row[k]) for k in forecast.METHODS} == ref["predictions"]
            lead = row["days_to_regional_mid_harvest"]
            if row["department"] in timing["departments"]:
                assert (
                    int(lead)
                    == (date.fromisoformat(midpoint) - date.fromisoformat(row["as_of"])).days
                )
            else:
                assert lead == ""
        folds = table(archive, "folds.csv")
        assert [f["model_sha256"] for f in folds] == [f["model_sha256"] for f in data["folds"]]
        assert {r["id"] for r in table(archive, "excluded.csv")} == {
            r["id"] for r in data["excluded"]
        }
        scores = table(archive, "scores.csv")
        assert len(scores) == 5 * 2 * 3 and {s["period"] for s in scores} == {"all", "2025"}
        metric = data["primary_metric"]
        for row in scores:
            horizon = data["horizons"][int(row["month"]) - 4]
            assert float(row[metric]) == horizon["scores"][row["model"]][metric]
        if target == "drop_10":
            calibration = table(archive, "calibration.csv")
            assert len(calibration) == 5 * 3 * 5
            assert sum(int(r["n"]) for r in calibration) == 15 * data["counts"]["paired"]
        else:
            assert "calibration.csv" not in archive.namelist()
