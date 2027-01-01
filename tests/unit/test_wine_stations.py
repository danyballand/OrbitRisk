"""Verify what changes when the station or optical archive changes."""

import csv
import hashlib
import io
import json
from datetime import date
from statistics import mean
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import frost_stations, station_pairs, wine_frost, wine_stations
from orbitrisk.timeseries import frost_backtest, frost_density

BASE = "/v2/wine-stations/wine"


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


def test_no_local_zero_filling_and_no_threshold_rounding():
    station = frost_stations.report()["33-2021-0"]
    minima = dict.fromkeys(station["minima"], 0.0)
    minima.pop("2021-03-01")
    minima["2021-03-02"] = -1
    minima["2021-04-04"] = -0.1
    row = frost_density.local_station(station | dict(minima=minima), 2021)
    assert row["missing_months"] == [3]
    assert row["frost_dates"] == ["2021-04-04"]
    assert frost_density.local_station(None, 2021) is None
    with pytest.raises(ValueError):
        frost_density.local_station(station | dict(minima=minima), 2020)


def test_local_features_never_dated_and_window_counts_not_summed():
    pair = dict(
        before=dict(key="a"), after=dict(key="b"), ndvi=dict(delta=0.1), ndmi=dict(delta=-0.1)
    )
    row = dict(
        year=2021,
        department="33",
        region="75",
        station=["x", "y"],
        window_dates=[["2021-03-01", "2021-04-01"], []],
        weather_available=None,
        missing=[],
        groups=[[pair], [pair]],
    )
    cutoff = date(2021, 8, 1)
    assert frost_backtest.features(row, cutoff, "dated")[0] is None
    case, reason = frost_backtest.features(row, cutoff, "retrospective")
    assert reason is None and case["available"] is None
    assert case["x"] == dict(
        frost_days=1, late_frost=0.5, last_frost=16, ndvi_change=0.1, ndmi_change=-0.1
    )
    assert case["pairs"] == [["a", "b"]]
    assert frost_backtest.features(row | dict(missing=[4]), cutoff, "retrospective")[0] is None


def test_contrast_uses_all_four_masks_and_common_threshold():
    old = dict(id="1", before=dict(key="a"), after=dict(key="b"))
    new = dict(id="2", before=dict(key="c"), after=dict(key="d"))
    grids = {
        k: np.full((2, 10, 10), v, dtype=np.uint8)
        for k, v in zip("abcd", (91, 80, 74, 89), strict=True)
    }
    grids["a"][:, :2] = 254
    grids["d"][:, 2:4] = 254
    grids["b"][:, :2] = 180
    common = station_pairs.contrast({}, old, new, grids, 100)
    assert common["common"] == 60 and common["ndvi"] == dict(initial=-0.11, enriched=0.15)
    grids["c"][:, 4, 0] = 254
    assert station_pairs.contrast({}, old, new, grids, 100)["ndmi"] is None
    assert station_pairs.contrast({}, None, new, grids, 100)["common"] is None


@pytest.mark.parametrize("suffix", ["", "/pairs/bogus", "/export"])
def test_stations_local_only(client, monkeypatch, suffix):
    path = BASE + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def test_observations_and_real_gironde_comparison(client):
    response = client.get(BASE)
    assert response.status_code == 200 and response.headers["content-encoding"] == "gzip"
    data = response.json()
    assert data == wine_stations.report()
    assert data["comparison"]["nearer"] == data["comparison"]["locations"] == 187
    result = data["summary"]
    assert result["base"]["pairs"] == 55 and result["base"]["shots"] == 1472
    assert result["base"]["dated"] == wine_frost.report()["summary"]["dated"]
    assert result["dense"]["shots"] > result["base"]["shots"]
    assert result["near"]["matched_seasons"] == 39
    assert result["combined"]["matched_seasons"] >= 39
    assert result["combined"]["dated"] is result["near"]["dated"] is None
    assert result["dense"]["timely_seasons"] >= result["base"]["timely_seasons"]
    w = next(
        w
        for s in data["sites"]
        if s["code"] == "33"
        for r in s["seasons"]
        if r["year"] == 2021
        for w in r["windows"]
        if w["position"] == 0
    )
    day = "2021-04-07"
    assert w["local"]["minima"][day] == 0.5
    assert day in w["synop"]["frost_dates"] and day not in w["local"]["frost_dates"]
    c = next(c for c in w["contrasts"]["synop"] if c["start"] == day)
    assert c["common"] == 2922 and c["ndvi"]["initial"] == -0.05447
    assert c["enriched"] != c["initial"]
    uri = BASE + "/pairs/" + c["enriched"]
    pair = client.get(uri).json()
    assert pair["weather_context"] == "synop" and day not in pair["local_frost_dates"]
    assert pair["local_timely"] is None and pair["local_distance_km"] < pair["distance_km"]
    assert pair["ndvi"]["delta"] == c["ndvi"]["enriched"]
    assert client.get(BASE + "/pairs/unknown").status_code == 404


def test_held_out_scores_and_no_revision_in_dated_folds():
    data = wine_stations.report()
    with ZipFile(wine_stations.SNAPSHOT) as z, ZipFile(wine_frost.SNAPSHOT) as reference:
        fits = json.loads(z.read("fits.json"))
        assert fits["base"] == json.loads(reference.read("fits.json"))
    for v, folds in fits.items():
        local = v in frost_density.LOCAL
        for f in folds:
            cutoff = f["as_of"]
            assert not local or f["panel"] == "retrospective"
            for row in f["train"]:
                assert row["year"] <= int(cutoff[:4]) - 2 and row["label_available"] < cutoff
                assert row["region"] != f["region"]
            for row in f["test"]:
                assert "y" not in row and row["region"] == f["region"]
            for row in f["test"] + f["train"]:
                if f["panel"] == "dated":
                    assert row["weather_available"] < cutoff and row["available"] < cutoff
                elif local:
                    assert row["weather_available"] is row["available"] is None
        for panel in frost_backtest.PANELS:
            score = data["summary"][v][panel]
            if score is None:
                continue
            rows = [
                (p, r["actual"])
                for s in data["sites"]
                for r in s["seasons"]
                if (p := r["predictions"][v][panel])
                and p["imagery"] is not None
                and r["actual"] is not None
            ]
            assert score["n"] == len(rows)
            for k in ("weather", "imagery"):
                assert score["brier_" + k] == pytest.approx(mean((p[k] - y) ** 2 for p, y in rows))


def test_exports_are_auditable_and_match_map(client):
    data = wine_stations.report()
    response = client.get(BASE + "/export")
    assert (
        response.status_code == 200
        and data["version"][:10] in response.headers["content-disposition"]
    )
    with ZipFile(io.BytesIO(response.content)) as z:

        def table(name):
            return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))

        assert json.loads(z.read("manifest.json")) == data
        for name, digest in data["inputs"].items():
            assert hashlib.sha256(z.read("inputs/" + name)).hexdigest() == digest
        for name, digest in data["files"].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        assert len(table("temperatures")) == 187 * 122
        assert len(table("windows")) == 187
        assert len(table("shots")) == data["summary"]["dense"]["shots"]
        assert len(table("matches")) == sum(v["pairs"] for v in data["summary"].values())
        assert len(table("forecasts")) == 80 * 6
        assert len(table("parcels")) == len(json.loads(z.read("parcel_cells.geojson"))["features"])
        row = next(
            r
            for r in table("contrasts")
            if r["department"] == "33"
            and r["position"] == "0"
            and r["start"] == "2021-04-07"
            and r["source"] == "synop"
        )
        arrays = {}
        for v in ("initial", "enriched"):
            with MemoryFile(z.read(f"rasters/{row[v]}.tif")) as mem, mem.open() as ds:
                assert ds.crs is not None and ds.res == (20, 20)
                arrays[v] = ds.read(3)
        visible = (arrays["initial"] != -32768) & (arrays["enriched"] != -32768)
        assert int(visible.sum()) == int(row["common"])
        for v, delta in arrays.items():
            assert delta[visible].mean() / 100 == pytest.approx(float(row["ndvi_" + v]), abs=5.1e-7)
