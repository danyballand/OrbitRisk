"""Local access and offline reproducibility of signal experiments."""

import csv
import hashlib
import io
import json
from typing import get_args
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import harvest, signals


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
def test_signals_are_local_and_authenticated(client, monkeypatch, suffix):
    path = "/v2/signals/wheat" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def test_export_rejects_tampered_audit_file(tmp_path, monkeypatch):
    path = tmp_path / "altered.zip"
    data = dict(
        schema=1, crop="wine", files={"folds.json": hashlib.sha256(b"original").hexdigest()}
    )
    with ZipFile(path, "w") as archive:
        archive.writestr("wine.json", json.dumps(data))
        archive.writestr("wine/folds.json", b"changed")
    monkeypatch.setattr(signals, "SNAPSHOT", path)
    signals.report.cache_clear()
    try:
        with pytest.raises(ValueError, match="folds.json"):
            signals.bundle("wine")
    finally:
        signals.report.cache_clear()


def test_export_preserves_signals_present_only_on_the_pilot_panel():
    def panel(key, method, field):
        row = dict(
            department="02",
            region="32",
            x={field: 0.321},
            predictions={"forest": {method: 0.123}},
        )
        period = dict(month=6, year=2025, observed_through="2025-04-30", rows=[row])
        return dict(key=key, methods=[method], periods=[period])

    data = dict(
        regions={"32": "Hauts-de-France"},
        panels=[panel("country", "water", "soil"), panel("pilot", "parcel", "ndmi")],
    )
    body = signals.csv_table(signals.predictions(data))
    national, pilot = csv.DictReader(io.StringIO(body.decode()))
    assert national["x_ndmi"] == national["p_forest_parcel"] == ""
    assert pilot["x_soil"] == pilot["p_forest_water"] == ""
    assert pilot["x_ndmi"] == "0.321"
    assert pilot["p_forest_parcel"] == "0.123"


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_offline_tables_reproduce_the_api(client, crop):
    path = f"/v2/signals/{crop}"
    data = client.get(path).raise_for_status().json()
    with ZipFile(signals.SNAPSHOT) as snapshot:
        assert data["version"] == hashlib.sha256(snapshot.read(f"{crop}.json")).hexdigest()
    response = client.get(path + "/export").raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "no-store"
    assert f"signaux-{crop}-{data['version'][:10]}.zip" in response.headers["content-disposition"]
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert json.loads(archive.read("manifest.json")) == data
        assert {"sources.json", "folds.json"} <= set(data["files"])
        for name, digest in data["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        predictions = list(csv.DictReader(io.StringIO(archive.read("predictions.csv").decode())))
        scores = list(csv.DictReader(io.StringIO(archive.read("scores.csv").decode())))

    assert predictions and scores
    expected = [
        (panel["key"], row)
        for panel in data["panels"]
        for period in panel["periods"]
        for row in period["rows"]
    ]
    for (panel, row), exported in zip(expected, predictions, strict=True):
        assert exported["panel"] == panel
        assert exported["region_name"] == data["regions"][row["region"]]
        for field in ("department", "region", "as_of", "observed_through", "actual", "frequency"):
            assert exported[field] == str(row[field])
        for key, measurement in row["x"].items():
            assert float(exported[f"x_{key}"]) == measurement
        for algorithm, group in row["predictions"].items():
            for method, probability in group.items():
                assert float(exported[f"p_{algorithm}_{method}"]) == probability

    summaries = {
        (panel["key"], summary["month"]): summary
        for panel in data["panels"]
        for summary in panel["summary"]
    }
    assert {s["scope"] for s in scores} == {"paired", "annual", "regional", "without_year"}
    assert {s["algorithm"] for s in scores} == {"forest", "logit"}
    for row in scores:
        summary = summaries[row["panel"], int(row["month"])]
        if row["scope"] == "paired":
            values = summary["scores"]
            stability = summary["stability"][row["algorithm"]].get(row["method"], {})
            for key, value in stability.items():
                assert row[key] == (str(value) if value is not None else "")
        elif row["scope"] == "regional":
            assert row["region_name"] == data["regions"][row["region"]]
            values = summary["regional"][row["region"]]
        else:
            values = summary[row["scope"]][row["year"]]
        for key, value in values[row["algorithm"]][row["method"]].items():
            assert row[key] == (str(value) if value is not None else "")
