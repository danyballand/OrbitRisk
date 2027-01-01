"""Cross-check forecasts against the actual archived feature matrix and fold parameters."""

import csv
import hashlib
import io
import json
from math import exp
from statistics import mean
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import wine_risks
from orbitrisk.timeseries import fields
from orbitrisk.timeseries import wine_risks as replay

BASE = "/v2/wine-risks/wine"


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
def test_wine_risks_local_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def test_report_real_issues_and_cohorts(client):
    response = client.get(BASE)
    assert response.status_code == 200 and response.headers["content-encoding"] == "gzip"
    assert client.get(BASE, headers={"Accept-Encoding": "identity"}).content == response.content
    report = response.json()
    assert report == wine_risks.report()
    assert len(report["sites"]) == 96
    rows = replay.rows(report["sites"])
    assert len(rows) == 1920
    assert all((r["probabilities"] is not None) == (r["reason"] is None) for r in rows)
    assert all(r["available"] < r["as_of"] for r in rows)
    gironde = next(r for r in rows if r["department"] == "33" and r["as_of"] == "2021-08-01")
    measures = gironde["observed"]
    assert measures["x"] == dict(
        frost_days=3,
        late_frost=1,
        dry_days=81,
        dry_spell=14,
        heat_days=5,
        heat_spell=5,
        hot_dry_days=4,
        heavy_days=3,
        peak5_mm=101.7,
    )
    assert measures["rain_start"] == "2021-06-16" and measures["rain_end"] == "2021-06-20"
    assert gironde["actual"] == 1 and gironde["probabilities"]["multi"] == pytest.approx(
        0.248659, abs=1e-6
    )
    for r in rows:
        if not r["observed"]:
            assert not r["probabilities"]
            continue
        days = report["series"][r["observed"]["series_key"]]
        assert days[-1]["rain_mm"] is None and days[-2]["date"] == r["observed"]["rain_through"]
        if r["probabilities"]:
            for name, effect in r["effects"].items():
                assert effect == r["probabilities"]["multi"] - r["probabilities"]["no_" + name]
    for h in report["horizons"]:
        verified = [
            r for r in rows if r["common"] and r["actual"] is not None and r["horizon"] == h
        ]
        stats = report["common"][str(h)]
        assert len(verified) == stats["n"] == 209 and stats["station_years"] == 93
        for model in report["models"]:
            assert stats["brier"][model] == pytest.approx(
                mean((r["actual"] - r["probabilities"][model]) ** 2 for r in verified)
            )
        stability = [r for r in report["stability"] if r["horizon"] == h]
        assert sum(r["n"] for r in stability if r["scope"] == "only") == len(verified)
        for row in stability:
            if row["scope"] == "except":
                kept = [r for r in verified if r["year"] != row["year"]]
                gain = mean(
                    (r["actual"] - r["probabilities"]["weather"]) ** 2
                    - (r["actual"] - r["probabilities"]["multi"]) ** 2
                    for r in kept
                )
                assert row["gain_vs_weather"] == pytest.approx(gain)


def test_export_and_reproduction_without_outcomes(client):
    response = client.get(BASE + "/export")
    report = wine_risks.report()
    assert report["version"][:10] in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    with ZipFile(io.BytesIO(response.content)) as z:
        for name, digest in report["files"].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        assert json.loads(z.read("manifest.json")) == report
        csv_rows = list(csv.DictReader(io.StringIO(z.read("predictions.csv").decode())))
        geo = json.loads(z.read("predictions.geojson"))
        assert len(geo["features"]) == len(csv_rows) == 1920
        assert len({f["id"] for f in geo["features"]}) == 1920
        assert all(f["geometry"] for f in geo["features"])
        inputs = json.loads(z.read("weather_folds.json"))
        fits = json.loads(z.read("models.json"))
        features = json.loads(z.read("features.json"))
    lookup = {(r["department"], r["as_of"]): r for r in csv_rows if r["p_multi"]}
    assert len(fits) == len(inputs) == 247
    for audit in fits:
        source = inputs[audit["fold"]]
        region, cutoff = audit["region"], audit["as_of"]
        assert source["region"] == region and source["as_of"] == cutoff
        train = [source["train"][i] for i in audit["train_indices"]]
        assert len(train) == audit["train_n"]
        for r in train:
            assert (
                fields.REGIONS[r["department"]] != region
                and r["station"] not in audit["excluded_stations"]
            )
            assert r["available"] < cutoff and r["year"] <= int(cutoff[:4]) - 2
        if not audit["models"]:
            continue
        for i in audit["test_indices"]:
            r = source["test"][i]
            assert "y" not in r and r["available"] < cutoff
            assert (
                fields.REGIONS[r["department"]] == region
                and r["station"] in audit["excluded_stations"]
            )
            point = lookup.pop((r["department"], cutoff))
            obs = features[point["series_key"]]
            assert obs["available"] < cutoff
            x = obs["observed"]["x"] | {"raw_" + k: v for k, v in r["x"].items()}
            for model, fit in audit["models"].items():
                if model == "frequency":
                    p = mean(c["y"] for c in train)
                else:
                    logit = fit["intercept"] + sum(
                        weight * (x[k] - center) / scale
                        for k, weight, center, scale in zip(
                            fit["features"], fit["coef"], fit["mean"], fit["scale"], strict=True
                        )
                    )
                    p = 1 / (1 + exp(-logit))
                assert float(point["p_" + model]) == pytest.approx(p, abs=1e-12)
    assert not lookup
