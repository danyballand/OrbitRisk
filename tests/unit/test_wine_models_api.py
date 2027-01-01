"""Access controls and reconciliation of portable model decisions with the source folds."""

import csv
import hashlib
import io
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import wine_models
from orbitrisk.timeseries import alert_models, fields

BASE = "/v2/wine-models/wine"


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
def test_wine_models_are_local_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get("/v2/wine-models/maize" + suffix).status_code == 404
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def _table(z, name):
    return csv.DictReader(io.StringIO(z.read(name + ".csv").decode()))


def test_audit_and_decisions_match_across_formats(client):
    data = client.get(BASE).json()
    assert data == wine_models.report()
    assert data["policy"]["trained_threshold"] is False
    response = client.get(BASE + "/export")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert data["version"][:10] in response.headers["content-disposition"]
    with ZipFile(io.BytesIO(response.content)) as z:
        assert not z.testzip() and json.loads(z.read("manifest.json")) == data
        for key, digest in data["files"].items():
            assert hashlib.sha256(z.read(key)).hexdigest() == digest
        fits = {(r["panel"], r["region"], r["as_of"]): r for r in json.loads(z.read("models.json"))}
        assert len(fits) == 305
        for panel in ("weather", "satellite"):
            for f in json.loads(z.read(panel + "_folds.json")):
                audit = fits.pop((panel, f["region"], f["as_of"]))
                assert audit["train_sha256"] == alert_models._digest(f["train"])
                assert audit["last_year"] <= int(f["as_of"][:4]) - 2
                assert all(
                    fields.REGIONS[r["department"]] != f["region"] and r["available"] < f["as_of"]
                    for r in f["train"]
                )
                assert [r["department"] for r in f["test"]] == audit["test_departments"]
        assert not fits
        geos = json.loads(z.read("predictions.geojson"))["features"]
        layer = {f["id"]: f["properties"] for f in geos}
        assert len(geos) == len(layer) == 480
        predictions = list(_table(z, "predictions"))
        assert len(predictions) == 2120
        for row in predictions:
            props = layer[f"{row['department']}-{row['year']}"]
            for method in data["models"]:
                prob = row["p_" + method]
                assert props[f"{row['panel']}_{method}_0{row['horizon']}"] == (
                    float(prob) if prob else None
                )
                assert bool(prob) != bool(row["reason"])
        for row in _table(z, "effects"):
            assert float(row["probability"]) - float(row["replaced"]) == pytest.approx(
                float(row["effect"]), abs=1e-12
            )
        thresholds = list(_table(z, "thresholds"))
        assert len(thresholds) == 7200
        for row in thresholds:
            assert sum(int(row[k]) for k in ("tp", "fp", "tn", "fn")) == int(row["n"])


def test_calibration_reconstructs_both_probabilities_and_outcomes():
    data = wine_models.report()
    rows = wine_models.calibration(data)
    for panel, scopes in data["summary"].items():
        for scope, scores in scopes.items():
            for date in scores["dates"]:
                for model, m in date["methods"].items():
                    bins = [
                        b
                        for b in rows
                        if (b["panel"], b["scope"], b["model"], b["horizon"])
                        == (panel, scope, model, date["horizon"])
                    ]
                    assert len(bins) == 10
                    assert sum(b["n"] for b in bins) == date["n"]
                    assert sum(b["positives"] for b in bins) == date["positives"]
                    assert sum(
                        (b["mean_probability"] or 0) * b["n"] for b in bins
                    ) == pytest.approx(m["mean_probability"] * date["n"])


def test_wrong_source_edition_prevents_export(monkeypatch):
    data = wine_models.report()
    monkeypatch.setattr(wine_models, "report", lambda: data | dict(calendar_sha256="changed"))
    with pytest.raises(ValueError, match="Édition"):
        wine_models.bundle()
