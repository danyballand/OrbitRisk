"""Verify matching, time cutoffs, image selection and the complete exported calculation."""

import csv
import hashlib
import io
import json
from datetime import date
from math import exp
from statistics import mean
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import wine_fusion, wine_risks
from orbitrisk.catalog.wine_fusion_build import Observations
from orbitrisk.timeseries import fields
from orbitrisk.timeseries import wine_fusion as replay

BASE = "/v2/wine-fusion/wine"
IMAGE = "/image/33/2024/7/dated/ndvi.png"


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
def test_local_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")
def test_only_selected_images_are_served(client):
    response = client.get(BASE + IMAGE)
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")
    assert response.content != client.get(BASE + IMAGE.replace("ndvi", "ndmi")).content
    assert client.get(BASE + IMAGE.replace("2024", "2021")).status_code == 404
    assert (
        client.get(BASE + IMAGE.replace("2024", "2021").replace("dated", "combined")).status_code
        == 200
    )
    assert client.get(BASE + IMAGE.replace("/33/", "/75/")).status_code == 404
    assert client.get(BASE + IMAGE.replace("dated", "regional")).status_code == 422
    assert client.get(BASE + IMAGE.replace("ndvi", "soil")).status_code == 422


def test_dated_selection_ignores_undated_environment(monkeypatch):
    def forbidden(*args):
        pytest.fail("A signal without a publication date entered dated eligibility.")

    monkeypatch.setattr(Observations, "regional", forbidden)
    monkeypatch.setattr("orbitrisk.catalog.risks_sentinel.load", lambda: {})
    obs = Observations({"33"})
    assert obs.signals("33", 2024, 7, date(2024, 7, 1), "dated")["reason"]
    valid = dict(s2_ndvi=0.4, s2_ndmi=0.1)
    monkeypatch.setattr(obs, "imagery", lambda *a: dict(x=valid, available="2024-06-30"))
    assert obs.signals("33", 2024, 7, date(2024, 7, 1), "dated")["x"] == valid
    row = dict(department="33", year=2024, x={}, index=0)
    fold = dict(horizon=7, as_of="2024-07-01", region=fields.REGIONS["33"])
    for x, stamp in ((valid, "2024-07-01"), (valid | dict(soil_mm=5), "2024-06-30")):

        def invalid(*args, x=x, stamp=stamp):
            return dict(reason=None, available=stamp, x=x)

        with pytest.raises(ValueError, match="volet daté"):
            replay.fit("dated", fold, dict(train=[], test=[row]), invalid)


def test_paired_scores_and_no_missing_outcome_imputation(client):
    response = client.get(BASE)
    assert response.status_code == 200 and response.headers["content-encoding"] == "gzip"
    assert client.get(BASE, headers={"Accept-Encoding": "identity"}).content == response.content
    report = response.json()
    assert report == wine_fusion.report()
    assert report["risks_sha256"] == wine_risks.report()["version"]
    assert report["models"] == replay.MODELS
    for panel, expected, common in [
        ("regional", [258, 288, 255, 253], 205),
        ("dated", [14, 17, 11, 12], 7),
        ("combined", [25, 29, 22, 22], 15),
    ]:
        rows = replay.rows(report["sites"], panel)
        assert len(rows) == (1920 if panel == "regional" else 200)
        for r in rows:
            assert (r["probabilities"] is not None) == (r["reason"] is None)
            if r["probabilities"]:
                assert r["last_year"] <= r["year"] - 2 and r["train_n"] >= 10
                assert r["probabilities"].keys() == report["models"][panel].keys()
            if panel == "dated":
                assert r["environment"] is None
                if r["sentinel"]:
                    assert r["sentinel"]["available"] < r["as_of"]
        for h, n in zip(report["horizons"], expected, strict=True):
            stats = report["summary"][panel][str(h)]
            issued = [r for r in rows if r["horizon"] == h and r["probabilities"]]
            verified = [r for r in issued if r["actual"] is not None]
            assert len(issued) == stats["issued"]
            assert len(verified) == stats["n"] == n
            assert (
                sum(r["common"] for r in verified) == report["common"][panel][str(h)]["n"] == common
            )
            for method, brier in stats["brier"].items():
                assert brier == pytest.approx(
                    mean((r["probabilities"][method] - r["actual"]) ** 2 for r in verified)
                )
    assert report["annual"]["dated"]["2021"]["7"]["brier"]["sentinel"] is None
    assert report["summary"]["dated"]["7"]["brier"] == pytest.approx(
        dict(multi=0.302070, sentinel=0.292023, frequency=0.26031), abs=0.00001
    )


def test_reconstruct_every_probability_from_export(client):
    report = wine_fusion.report()
    response = client.get(BASE + "/export")
    assert response.status_code == 200 and response.content == wine_fusion.bundle()
    assert report["version"][:10] in response.headers["content-disposition"]
    with ZipFile(io.BytesIO(response.content)) as z:
        for name, digest in report["files"].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        assert json.loads(z.read("manifest.json")) == report
        rows = list(csv.DictReader(io.StringIO(z.read("predictions.csv").decode())))
        geo = json.loads(z.read("predictions.geojson"))
        assert len({f["id"] for f in geo["features"]}) == len(rows) == 2320
        assert all(f["geometry"] for f in geo["features"])
        folds, models, features, env, sat = [
            json.loads(z.read(k + ".json"))
            for k in ("weather_folds", "models", "features", "environment", "sentinel")
        ]
    assert len(models) == 3 * len(folds) == 741
    assert not any(r["soil_mm"] or r["ndvi"] for r in rows if r["panel"] == "dated")
    lookup = {(r["panel"], r["department"], r["as_of"]): r for r in rows if r["p_multi"]}
    for fit in models:
        source = folds[fit["fold"]]
        panel, h, cutoff = fit["panel"], fit["horizon"], fit["as_of"]
        assert source["as_of"] == cutoff and source["region"] == fit["region"]
        train = [source["train"][i] for i in fit["train_indices"]]
        assert len(train) == fit["train_n"] and sum(r["y"] for r in train) == fit["train_positives"]
        for r in train:
            assert fields.REGIONS[r["department"]] != fit["region"]
            assert r["station"] not in fit["excluded_stations"]
            assert r["available"] < cutoff and r["year"] <= int(cutoff[:4]) - 2
            key = f"{r['department']}-{r['year']}-{h}"
            if panel == "dated":
                obs = sat[key + "-" + cutoff]
                assert obs["available"] < cutoff
                assert all(s["key"].startswith("pixels/") for s in obs["shots"])
            else:
                years = env[key]["years"]
                assert len(years) >= 3 and min(years) >= r["year"] - 5 and max(years) < r["year"]
        if not fit["models"]:
            continue
        assert fit["models"].keys() == report["models"][panel].keys()
        for i in fit["test_indices"]:
            r = source["test"][i]
            assert "y" not in r and r["available"] < cutoff
            code = r["department"]
            point = lookup.pop((panel, code, cutoff))
            sample = features[f"{r['station']}-{r['year']}-{h}"]
            assert not sample["reason"] and sample["available"] < cutoff
            x = sample["observed"]["x"].copy()
            key = f"{code}-{r['year']}-{h}"
            if panel != "dated":
                x.update(env[key]["x"])
            if panel != "regional":
                obs = sat[key + "-" + (cutoff if panel == "dated" else "combined")]
                assert obs["month"] == h - 2 and obs["mask_year"] == r["year"] - 2
                assert obs["preview"]["key"] == point["preview"]
                x.update(obs["x"])
            for name, m in fit["models"].items():
                if name == "frequency":
                    p = mean(t["y"] for t in train)
                else:
                    assert m["features"] == report["models"][panel][name]
                    logit = m["intercept"] + sum(
                        w * (x[k] - center) / scale
                        for k, w, center, scale in zip(
                            m["features"], m["coef"], m["mean"], m["scale"], strict=True
                        )
                    )
                    p = 1 / (1 + exp(-logit))
                assert float(point["p_" + name]) == pytest.approx(p, abs=1e-12)
    assert not lookup
