"""Cross-check the archived July comparisons independently of the fitting pipeline."""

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
from orbitrisk.catalog import crop_comparison as archive
from orbitrisk.catalog import harvest, wine_network
from orbitrisk.timeseries import crop_comparison as study
from orbitrisk.timeseries import fields
from orbitrisk.timeseries import wine_network as original

BASE = "/v2/crop-comparison/"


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
def test_local_gate(client, monkeypatch, suffix):
    path = BASE + "wine" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "other.example"}).status_code == 403
    assert client.get(BASE + "unknown" + suffix).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def _check(rows, score):
    issued = [r for r in rows if r["probabilities"]]
    known = [r for r in issued if r["actual"] is not None]
    assert len(known) == score["n"] and len(issued) == score["issued"]
    assert sum(r["actual"] for r in known) == score["positives"]
    assert sum(r["calibrated"] for r in known) == score["calibrated_n"]
    assert sum(bool(r["calibration_weight"]) for r in known) == score["signal_n"]
    for m in study.METHODS:
        if not known:
            assert score["brier"][m] is None and score["mean"][m] is None
            continue
        p = [r["probabilities"][m] for r in known]
        assert all(0 <= v <= 1 for v in p)
        assert score["mean"][m] == pytest.approx(mean(p))
        errors = [(r["probabilities"][m] - r["actual"]) ** 2 for r in known]
        assert score["brier"][m] == pytest.approx(mean(errors))


@pytest.mark.parametrize("crop", harvest.LABELS)
def test_all_replayed_issues_and_sensitivity(client, crop):
    response = client.get(BASE + crop)
    assert response.status_code == 200 and response.headers["content-encoding"] == "gzip"
    decoded = client.get(BASE + crop, headers={"accept-encoding": "identity"})
    assert decoded.content == response.content
    data = response.json()
    assert data == archive.report(crop)
    assert data["crop"] == crop and bool(data["dated"]) == (crop == "wine")
    assert set(data["policy"]["features"]) == data["labels"].keys()
    assert set(data["policy"]["weather"]) < data["labels"].keys()
    assert len(data["labels"]) == 21
    sites = data["sites"]
    assert len(sites) == 96 and {s["code"] for s in sites} == harvest.DEPARTMENTS
    rows = study.rows(sites)
    assert len(rows) == 96 * 7
    for r in rows:
        p = r["probabilities"]
        assert bool(p) != bool(r["reason"])
        if p:
            assert set(p) == set(study.METHODS)
            assert r["reference_ha"] > 0 and None not in r["features"].values()
            assert r["last_year"] <= r["year"] - 2
            if r["calibrated"]:
                assert r["calibration_n"] >= 30 and 0 <= r["calibration_weight"] <= 1
                assert not r["calibration_reason"]
            else:
                assert r["calibration_reason"] and r["calibration_weight"] is None
                assert p["frequency"] == p["calibrated"]
    _check(rows, data["summary"])
    _check([r for r in rows if r["calibrated"]], data["adjusted"])
    for y in study.YEARS:
        _check([r for r in rows if r["year"] == y], data["annual"][str(y)])
        _check([r for r in rows if r["year"] != y], data["without_year"][str(y)])
    for m in study.METHODS:
        bins = [b for b in data["reliability"] if b["model"] == m]
        assert sum(b["n"] for b in bins) == data["summary"]["n"]
        assert sum(b["observed"] * b["n"] for b in bins) == pytest.approx(
            data["summary"]["positives"]
        )
        assert all(b["lower"] <= b["expected"] <= b["upper"] for b in bins)


@pytest.mark.parametrize("crop", harvest.LABELS)
def test_zip_reconstructs_regions_histories_and_eligibility(client, crop):
    response = client.get(BASE + crop + "/export")
    assert response.headers["content-type"] == "application/zip"
    with ZipFile(io.BytesIO(response.content)) as z:
        data = json.loads(z.read("manifest.json"))
        assert data["version"][:10] in response.headers["content-disposition"]
        hashes = json.loads(z.read("sha256.json"))
        assert set(hashes) == set(z.namelist()) - {"sha256.json"}
        for k, expected in hashes.items():
            assert hashlib.sha256(z.read(k)).hexdigest() == expected
        assert data["files"].items() <= hashes.items()
        samples = json.loads(z.read("observations.json"))
        folds = json.loads(z.read("folds.json"))
        rows = list(csv.DictReader(io.StringIO(z.read("predictions.csv").decode())))
        geo = json.loads(z.read("predictions.geojson"))["features"]
        assert len(rows) == len({g["id"] for g in geo}) == 672
        assert all(g["geometry"] for g in geo)
    assert len(folds) == 13 * 7
    lookup = {(r["department"], int(r["year"])): r for r in rows if r["p_logistic"]}
    for f in folds:
        year = f["year"]
        history = [
            s
            for s in samples
            if s["year"] <= year - 2
            and s["region"] != f["region"]
            and s["actual"] is not None
            and not s["reason"]
        ]
        assert [f"{s['department']}-{s['year']}" for s in history] == f["train"]
        assert f["train_n"] == len(history)
        assert f["train_positives"] == sum(s["actual"] for s in history)
        if not f["test"]:
            continue
        for inner in f["model"]["calibration_folds"]:
            assert max(inner["train_years"]) <= inner["year"] - 2 <= year - 4
        for code in f["test"]:
            assert fields.REGIONS[code] == f["region"]
            r = lookup.pop((code, year))
            assert float(r["p_frequency"]) == pytest.approx(f["train_positives"] / len(history))
    assert not lookup


def test_separate_dated_control_keeps_every_network_prediction():
    with ZipFile(io.BytesIO(archive.bundle("wine"))) as z:
        rows = json.loads(z.read("dated_predictions.json"))
        fits = json.loads(z.read("dated_folds.json"))
    data = archive.report("wine")
    base = wine_network.report()
    assert data["network_version"] == base["version"]
    expected = {
        (r["department"], r["year"]): r
        for r in original.rows(base["sites"], "dated")
        if r["probabilities"]
    }
    for f in fits:
        for r in f["inputs"]["train"]:
            assert fields.REGIONS[r["department"]] != f["region"]
            assert r["year"] <= f["year"] - 2 and r["station"] not in f["excluded_stations"]
        for r in f["inputs"]["test"]:
            assert "actual" not in r and "y" not in r and r["year"] == f["year"]
    for row in rows:
        old = expected.pop((row["department"], row["year"]))
        assert old["actual"] == row["actual"]
        for new, prior in (
            ("frequency", "frequency"),
            ("weather", "multi"),
            ("logistic", "satellite"),
        ):
            assert row["probabilities"][new] == pytest.approx(
                old["probabilities"][prior], abs=1e-12
            )
    assert not expected
    assert len(rows) == 62 and data["dated"]["n"] == 58
    _check(rows, data["dated"])
    assert data["dated_detail"]["annual"]["2023"]["calibrated_n"] == 0


@pytest.mark.parametrize("bad", ["target", "duplicate", "region", "future"])
def test_rejects_leakage_and_double_counting(bad):
    train = [dict(department="35", year=2020, y=0)]
    test = [dict(department="33", year=2024)]
    if bad == "target":
        test[0]["actual"] = 1
    elif bad == "duplicate":
        train *= 2
    elif bad == "region":
        train[0]["department"] = "24"
    else:
        train[0]["year"] = 2023
    with pytest.raises(ValueError):
        study.fit("75", 2024, train, test, ("a",), ("a", "b"))


def test_empty_scores_and_probability_one():
    _check([], study.score([]))
    row = dict(
        department="33",
        year=2024,
        actual=1,
        calibrated=True,
        calibration_weight=0.0,
        probabilities=dict.fromkeys(study.METHODS, 1.0),
    )
    stats = study.evaluate([row])
    assert len(stats["reliability"]) == len(study.METHODS)
    assert all(r["expected"] == r["upper"] == 1 for r in stats["reliability"])
    assert stats["summary"]["signal_n"] == 0
