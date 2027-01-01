"""Reconcile the archived calibration inputs and the local explorer."""

import csv
import hashlib
import io
import json
from statistics import mean
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import wine_calibration
from orbitrisk.timeseries import alert_calibration, fields

BASE = "/v2/wine-calibration/wine"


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
def test_wine_calibration_is_local_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get("/v2/wine-calibration/maize" + suffix).status_code == 404
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def _table(z, name):
    return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))


def test_exports_match_report_and_score_the_same_cases(client):
    data = client.get(BASE).json()
    assert data == wine_calibration.report()
    response = client.get(BASE + "/export")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert data["version"][:10] in response.headers["content-disposition"]
    with ZipFile(io.BytesIO(response.content)) as z:
        assert json.loads(z.read("manifest.json")) == data
        for key, digest in data["files"].items():
            assert hashlib.sha256(z.read(key)).hexdigest() == digest
        geo = json.loads(z.read("predictions.geojson"))["features"]
        layer = {f["id"]: f["properties"] for f in geo}
        assert len(geo) == len(layer) == 480
        predictions = _table(z, "predictions")
        assert len(predictions) == 1920
        assert sum(bool(row["raw"]) for row in predictions) == 1516
        assert sum(bool(row["calibrated"]) for row in predictions) == 560
        assert sum(row["verified"] == "True" for row in predictions) == 432
        for row in predictions:
            props = layer[f"{row['department']}-{row['year']}"]
            for model in data["models"]:
                score = row[model]
                assert props[f"{model}_0{row['horizon']}"] == (float(score) if score else None)
            assert bool(row["calibrated"]) != bool(row["reason"])
            assert (row["verified"] == "True") == bool(row["actual"] and row["calibrated"])
        groups = _table(z, "calibration")
        scores = _table(z, "scores")
        assert len(groups) == 600 and len(scores) == 120
        for score in scores:
            bins = [
                b for b in groups if all(score[k] == b[k] for k in ("year", "horizon", "model"))
            ]
            n = int(score["n"])
            assert len(bins) == 5 and sum(int(b["n"]) for b in bins) == n
            subset = [
                r
                for r in predictions
                if r["verified"] == "True"
                and r["horizon"] == score["horizon"]
                and score["year"] in ("all", r["year"])
            ]
            assert n == len(subset)
            if n:
                alerts = [r for r in subset if float(r[score["model"]]) >= 0.5]
                assert int(score["tp_50"]) == sum(r["actual"] == "1" for r in alerts)
                assert int(score["fp_50"]) == sum(r["actual"] == "0" for r in alerts)
                brier = mean((float(r[score["model"]]) - int(r["actual"])) ** 2 for r in subset)
                assert float(score["brier"]) == pytest.approx(brier)
                assert float(score["local_error"]) + float(score["level_error"]) == pytest.approx(
                    brier
                )
            else:
                assert not score["brier"] and not score["within_year_auc"]


def test_recompute_network_and_check_all_exclusions():
    with ZipFile(wine_calibration.SNAPSHOT) as z:
        fits = json.loads(z.read("adjustments.json"))
    assert len(fits) == 247
    for fit in fits:
        region = fit["region"]
        assert all(
            e["available"] < fit["as_of"]
            and e["year"] <= fit["year"] - 2
            and fields.REGIONS[e["department"]] != region
            for e in fit["history"]
        )
        for year, network in fit["networks"].items():
            assert network["excluded"] == region
            peers = {}
            for peer in network["fits"]:
                assert peer["region"] != region
                assert peer["as_of"] == f"{year}-{fit['horizon']:02d}-01"
                assert peer["train_available"] < peer["as_of"]
                assert max(peer["train_years"]) <= int(year) - 2
                assert all(fields.REGIONS[d] == peer["region"] for d in peer["raw"])
                peers.update(peer["raw"])
            if fit["reason"]:
                assert network["mean"] is None
                continue
            params = dict(epsilon=fit["epsilon"], coefficient=1, intercept=fit["offset"])
            assert network["mean"] == pytest.approx(
                mean(alert_calibration.apply(params, p) for p in peers.values())
            )
            if year == str(fit["year"]):
                assert fit["network_n"] == len(peers)
                assert fit["network"] == network["mean"]


@pytest.mark.parametrize("key", ["calendar_sha256", "models_sha256"])
def test_changed_source_blocks_export(monkeypatch, key):
    data = wine_calibration.report()
    monkeypatch.setattr(wine_calibration, "report", lambda: data | {key: "other"})
    with pytest.raises(ValueError, match="Édition"):
        wine_calibration.bundle()
