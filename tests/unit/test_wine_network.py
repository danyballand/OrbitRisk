"""Reproduce the July experiment from the portable export, including individual editions."""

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
from orbitrisk.catalog import training, wine_fusion, wine_network
from orbitrisk.catalog.wine_network_build import _modis
from orbitrisk.timeseries import fields
from orbitrisk.timeseries import wine_network as replay

BASE = "/v2/wine-network/wine"
IMAGE = "/image/33/2024/dated/ndvi.png"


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


@pytest.mark.parametrize("suffix", ["", "/export", IMAGE])
def test_local_gate(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")
def test_selected_windows_on_both_networks(client):
    assert client.get(BASE + IMAGE).content == wine_fusion.image("33", 2024, 7, "dated", "ndvi")
    rows = replay.rows(wine_network.report()["sites"], "dated")
    new = next(r for r in rows if r["group"] == "new" and r["probabilities"])
    png = client.get(BASE + f"/image/{new['department']}/{new['year']}/dated/ndmi.png")
    assert png.headers["content-type"] == "image/png" and png.content.startswith(b"\x89PNG")
    for code in ("33", new["department"]):
        path = BASE + f"/image/{code}/2021/dated/ndvi.png"
        assert client.get(path).status_code == 404
    assert client.get(BASE + "/image/33/2018/retrospective/ndvi.png").status_code == 200
    assert client.get(BASE + "/image/75/2024/dated/ndvi.png").status_code == 404
    assert client.get(BASE + IMAGE.replace("dated", "modis")).status_code == 422
    assert client.get(BASE + IMAGE.replace("2024", "2017")).status_code == 422
    assert client.get(BASE + IMAGE.replace("ndvi", "other")).status_code == 422


def test_modis_uses_only_valid_april_may_pairs_before_current_year(monkeypatch):
    table = training.load().tables["ndvi"]
    result = _modis("33", 2019)
    assert result["years"] == [2014, 2015, 2016, 2017, 2018]
    for k in ("ndvi", "delta"):
        metric = "ndvi_anomaly" if k == "ndvi" else "growth_anomaly"
        expected = table["33", 2019, 5][k] - mean(table["33", y, 5][k] for y in range(2014, 2019))
        assert result["x"][metric] == round(expected, 6)
    for year in (2014, 2016, 2018):
        monkeypatch.setitem(table["33", year, 5], "pair_samples", 0)
    assert _modis("33", 2019) is None


def test_scores_and_matching(client):
    response = client.get(BASE)
    assert response.status_code == 200 and response.headers["content-encoding"] == "gzip"
    assert client.get(BASE, headers={"Accept-Encoding": "identity"}).content == response.content
    report = response.json()
    assert report == wine_network.report()
    assert report["fusion_sha256"] == wine_fusion.report()["version"]
    assert report["models"] == replay.MODELS
    assert len(report["sites"]) == 96 and len(report["locations"]) == 35
    assert report["original"]["n"] == report["paired"]["n"] == 11
    assert report["original"]["brier"] == report["paired"]["previous"]["brier"]
    assert (
        report["original"]["brier"]["satellite"]
        == wine_fusion.report()["summary"]["dated"]["7"]["brier"]["sentinel"]
    )
    assert report["summary"]["dated"]["new"]["n"] > report["original"]["n"]
    for panel in replay.MODELS:
        roster = replay.rows(report["sites"], panel)
        assert len(roster) == 280
        for row in roster:
            assert bool(row["probabilities"]) != (row["reason"] is not None)
            assert not (row["modis"] and row["sentinel"])
            if row["probabilities"]:
                assert row["modis"] or row["sentinel"]
                assert row["last_year"] <= row["year"] - 2 and row["train_n"] >= 10
            if panel == "dated" and row["sentinel"]:
                assert row["sentinel"]["available"] < row["as_of"]
        for group, stats in report["summary"][panel].items():
            subset = [r for r in roster if group == "all" or r["group"] == group]
            issued = [r for r in subset if r["probabilities"]]
            checked = [r for r in issued if r["actual"] is not None]
            assert len(checked) == stats["n"] and len(issued) == stats["issued"]
            assert sum(bool(r["modis"] or r["sentinel"]) for r in subset) == stats["observed"]
            assert len(subset) == stats["total"]
            for method, brier in stats["brier"].items():
                assert brier == pytest.approx(
                    mean((r["probabilities"][method] - r["actual"]) ** 2 for r in checked)
                )
        stability = [r for r in report["stability"] if r["panel"] == panel]
        for check in stability:
            subset = [r for r in roster if r["year"] != check["year"]]
            stats = replay.score(subset)
            assert stats["n"] == check["n"]
            for k in ("multi", "frequency"):
                assert check["gain_vs_" + k] == pytest.approx(
                    stats["brier"][k] - stats["brier"]["satellite"]
                )
    assert report["annual"]["modis"]["2018"]["all"]["n"] == 0
    assert report["annual"]["modis"]["2019"]["all"]["n"] > 0
    assert report["annual"]["dated"]["2021"]["all"]["brier"]["multi"] is None


def _inputs(r, fit, samples, modis, sentinel):
    code, year = r["department"], r["year"]
    obs = samples[f"{r['station']}-{year}-7"]
    assert not obs["reason"] and r["available"] < fit["as_of"]
    x = obs["observed"]["x"].copy()
    key = f"{code}-{year}"
    if fit["panel"] == "modis":
        source = modis[key]
        assert min(source["years"]) >= year - 5 and max(source["years"]) < year
    else:
        dated = fit["panel"] == "dated"
        source = sentinel[key + "-" + (fit["as_of"] if dated else "retrospective")]
        assert source["mask_year"] == year - 2 and source["month"] == 5
        assert source["preview"] in source["shots"]
        if dated:
            assert (
                max(s["available"] for s in source["shots"]) == source["available"] < fit["as_of"]
            )
            assert obs["available"] < fit["as_of"]
    return x | source["x"]


def test_reconstruct_held_out_scores_from_export(client):
    response = client.get(BASE + "/export")
    report = wine_network.report()
    assert (
        response.status_code == 200
        and report["version"][:10] in response.headers["content-disposition"]
    )
    with ZipFile(io.BytesIO(response.content)) as z:
        assert json.loads(z.read("manifest.json")) == report
        for name, sha in report["files"].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == sha
        folds, models, samples, modis, sentinel = [
            json.loads(z.read(k + ".json"))
            for k in ("folds", "models", "features", "modis", "sentinel")
        ]
        rows = list(csv.DictReader(io.StringIO(z.read("predictions.csv").decode())))
        geo = json.loads(z.read("predictions.geojson"))
        assert len({f["id"] for f in geo["features"]}) == len(rows) == 840
        assert all(f["geometry"] for f in geo["features"])
    lookup = {(r["panel"], r["department"], r["as_of"]): r for r in rows if r["p_multi"]}
    assert len(folds) == 86 and len(models) == 210
    for fit in models:
        source = folds[fit["fold"]]
        panel, cutoff, region = fit["panel"], fit["as_of"], fit["region"]
        assert source["as_of"] == cutoff and source["region"] == region
        assert panel == "modis" or cutoff >= "2021-07-01"
        train = [source["train"][i] for i in fit["train_indices"]]
        assert len(train) == fit["train_n"] and sum(r["y"] for r in train) == fit["train_positives"]
        for r in train:
            assert (
                fields.REGIONS[r["department"]] != region
                and r["station"] not in fit["excluded_stations"]
            )
            assert r["year"] <= int(cutoff[:4]) - 2 and r["department"] in report["locations"]
        if not fit["models"]:
            continue
        training_rows = [_inputs(r, fit, samples, modis, sentinel) for r in train]
        for i in fit["test_indices"]:
            r = source["test"][i]
            assert "y" not in r and fields.REGIONS[r["department"]] == region
            expected = lookup.pop((panel, r["department"], cutoff))
            x = _inputs(r, fit, samples, modis, sentinel)
            for name, m in fit["models"].items():
                if name == "frequency":
                    p = mean(t["y"] for t in train)
                else:
                    assert m["features"] == report["models"][panel][name]
                    assert m["mean"] == pytest.approx(
                        [mean(t[k] for t in training_rows) for k in m["features"]]
                    )
                    logit = m["intercept"] + sum(
                        w * (x[k] - center) / scale
                        for k, w, center, scale in zip(
                            m["features"], m["coef"], m["mean"], m["scale"], strict=True
                        )
                    )
                    p = 1 / (1 + exp(-logit))
                assert float(expected["p_" + name]) == pytest.approx(p, abs=1e-12)
    assert not lookup
