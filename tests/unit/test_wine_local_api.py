"""Reconcile local forecast exports, dated folds, geographic joins and pair scores."""

import csv
import hashlib
import io
import json
from collections import defaultdict
from statistics import mean
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import wine_local
from orbitrisk.timeseries import fields

BASE = "/v2/wine-local/wine"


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
def test_neighbors_are_local_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get("/v2/wine-local/maize" + suffix).status_code == 404
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def _table(z, name):
    return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))


def test_archive_reconciles_every_pair_model_and_department(client):
    data = client.get(BASE).json()
    assert data == wine_local.report()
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
        index = {}
        for r in predictions:
            props = layer[f"{r['department']}-{r['year']}"]
            index[r["department"], r["year"], r["horizon"], r["panel"]] = r
            if r["panel"] == "dated":
                assert not any(r[k] for k in ("ndvi", "ndvi_anomaly", "soil_mm", "root_anomaly"))
            for m in data["models"][r["panel"]]:
                p = r["p_" + m]
                assert props[f"{r['panel']}_{m}_0{r['horizon']}"] == (float(p) if p else None)
                assert bool(p) != bool(r["reason"])
        assert len(predictions) == len(index) == 3840
        edges = json.loads(z.read("neighbors.geojson"))["features"]
        distances = {f["id"]: f["properties"]["km"] for f in edges}
        assert len(edges) == len(distances) == 457
        assert all(f["geometry"]["type"] == "LineString" for f in edges)
        pairs = _table(z, "pairs")
        assert len(pairs) == len(edges) * 5 * 4 * 2
        scores = defaultdict(list)
        for link in pairs:
            a, b = link["department_a"], link["department_b"]
            year, h, panel = link["year"], link["horizon"], link["panel"]
            assert a < b and link["edge"] == a + "-" + b
            assert float(link["km"]) == distances[link["edge"]] <= 150
            x, y = index[a, year, h, panel], index[b, year, h, panel]
            eligible = (
                x["station"] != y["station"]
                and not x["reason"]
                and not y["reason"]
                and {x["actual"], y["actual"]} == {"0", "1"}
            )
            assert bool(link["reason"]) != eligible
            for m in data["models"][panel]:
                value = link["score_" + m]
                if not eligible:
                    assert not value
                    continue
                margin = (float(x["p_" + m]) - float(y["p_" + m])) * (
                    int(x["actual"]) - int(y["actual"])
                )
                correct = 0.5 if abs(margin) <= 1e-12 else float(margin > 0)
                assert float(value) == correct
                for scope in (year, "all"):
                    scores[scope, h, panel, m].append(correct)
        summary = _table(z, "scores")
        assert len(summary) == 216
        for r in summary:
            series = scores[r["year"], r["horizon"], r["panel"], r["model"]]
            assert len(series) == int(r["pairs"])
            assert int(r["wins"]) == series.count(1.0)
            if series:
                assert mean(series) == pytest.approx(float(r["near_auc"]))
            else:
                assert r["near_auc"] == ""
        assert len(_table(z, "sensitivity")) == len(data["sensitivity"]) == 324


def test_audit_has_no_test_regions_or_future_results():
    with ZipFile(wine_local.SNAPSHOT) as z:
        fits = json.loads(z.read("models.json"))
    with ZipFile(wine_local.wine_calendar.SNAPSHOT) as z:
        folds = {(r["region"], r["as_of"]): r for r in json.loads(z.read("weather_folds.json"))}
    assert len(folds) == len(fits) == 247
    for fit in fits:
        fold = folds.pop((fit["region"], fit["as_of"]))
        for p in ("dated", "extended"):
            info = fit[p]
            ids = info["train_indices"]
            assert len(ids) == len(set(ids)) == info["train_n"]
            if p == "extended":
                assert set(ids) <= set(fit["dated"]["train_indices"])
            assert all(
                fields.REGIONS[fold["train"][i]["department"]] != fit["region"]
                and fold["train"][i]["available"] < fit["as_of"]
                and fold["train"][i]["year"] <= int(fit["as_of"][:4]) - 2
                for i in ids
            )
    assert not folds


@pytest.mark.parametrize("key", ["calendar_sha256", "models_sha256"])
def test_wrong_origin_blocks_export(monkeypatch, key):
    data = wine_local.report()
    monkeypatch.setattr(wine_local, "report", lambda: data | {key: "other"})
    with pytest.raises(ValueError, match="Éditions"):
        wine_local.bundle()
