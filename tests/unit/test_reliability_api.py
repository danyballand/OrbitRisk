"""Local access and reconstructible exports of regional yield alert simulations."""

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
from orbitrisk.catalog import harvest, reliability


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
def test_reliability_is_local_and_authenticated(client, monkeypatch, suffix):
    path = "/v2/reliability/wheat" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_region_explanations_and_scores_survive_download(client, crop):
    path = f"/v2/reliability/{crop}"
    data = client.get(path).raise_for_status().json()
    with ZipFile(reliability.SNAPSHOT) as source:
        assert data["version"] == hashlib.sha256(source.read(f"{crop}.json")).hexdigest()
    response = client.get(path + "/export").raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["cache-control"] == "no-store"
    assert f"fiabilite-{crop}-{data['version'][:10]}.zip" in response.headers["content-disposition"]
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert json.loads(archive.read("manifest.json")) == data
        assert {"sources.json", "folds.json", "history.csv", "calibration.json"} <= set(
            data["files"]
        )
        for name, digest in data["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        predictions = list(csv.DictReader(io.StringIO(archive.read("predictions.csv").decode())))
        scores = list(csv.DictReader(io.StringIO(archive.read("scores.csv").decode())))

    rows = [r for period in data["periods"] for r in period["rows"]]
    assert rows and scores
    for row, exported in zip(rows, predictions, strict=True):
        assert exported["region_name"] == data["regions"][row["region"]]
        for field in ("department", "region", "as_of", "paired", "strict", "alert", "national"):
            assert exported[field] == (str(row[field]) if row[field] is not None else "")
        total = float(exported["base"])
        for field in data["features"]:
            key = field["key"]
            assert float(exported["x_" + key]) == row["x"][key]
            weight = float(exported["contribution_" + key])
            assert weight == row["contributions"][key]
            total += weight
        assert total == pytest.approx(row["balanced"], abs=1e-10)

    summary = {s["month"]: s for s in data["summary"]}
    assert {s["scope"] for s in scores} == {"paired", "annual", "regional", "without_year"}
    assert {s["method"] for s in scores} == {"national", "alert", "strict"}
    for row in scores:
        report = summary[int(row["month"])]
        if row["scope"] == "paired":
            group = report["scores"]
        elif row["scope"] == "regional":
            assert row["region_name"] == data["regions"][row["region"]]
            group = report["regional"][row["region"]]
        else:
            group = report[row["scope"]][row["year"]]
        for key, value in group[row["method"]].items():
            assert row[key] == (str(value) if value is not None else "")


def test_export_rejects_tampered_audit_file(tmp_path, monkeypatch):
    path = tmp_path / "altered.zip"
    data = dict(
        schema=1, crop="wine", files={"history.csv": hashlib.sha256(b"original").hexdigest()}
    )
    with ZipFile(path, "w") as archive:
        archive.writestr("wine.json", json.dumps(data))
        archive.writestr("wine/history.csv", b"changed")
    monkeypatch.setattr(reliability, "SNAPSHOT", path)
    reliability.report.cache_clear()
    try:
        with pytest.raises(ValueError, match="history.csv"):
            reliability.bundle("wine")
    finally:
        reliability.report.cache_clear()
