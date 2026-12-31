"""Signal windows, historical controls and geographic separation of training data."""

import gzip
import json
from copy import deepcopy

import pytest

from orbitrisk.catalog import daily_signals, soil_water
from orbitrisk.timeseries import backtest, signal_features, signal_models


def test_stock_archive_rejects_gaps_bad_values_and_inconsistent_units():
    raw = gzip.decompress(soil_water.SNAPSHOT.read_bytes())
    original = json.loads(raw)
    assert len(soil_water.decode(raw)["records"]) == 17 * 12 * 96
    for change in (dict(soil_mm=-1), dict(coverage=101), dict(soil_mm=None), dict(month=2)):
        data = deepcopy(original)
        data["records"][0].update(change)
        with pytest.raises(ValueError):
            soil_water.decode(json.dumps(data).encode())
    data = json.loads(raw)
    data["records"].pop()
    with pytest.raises(ValueError, match="incomplète"):
        soil_water.decode(json.dumps(data).encode())
    data["meta"]["units"]["soil_mm"] = "cm"
    with pytest.raises(ValueError, match="unité"):
        soil_water.decode(json.dumps(data).encode())


def test_prior_five_calendars_never_use_current_or_future_values():
    # An outlier before N−5, a distinct current month and a future outlier.
    daily, water, modis = {}, {}, {}
    for year in range(2018, 2026):
        prior = 2019 <= year < 2024
        key = ("01", year, 4)
        wet = 0.3 if prior else 0.8
        water[key] = dict(soil_mm=wet * 100, coverage=100)
        modis[key] = dict(
            ndvi=wet, delta=wet / 2, samples=20, pair_samples=18, coverage=90, pair_coverage=80
        )
        for month in range(1, 7):
            daily["01", year, month] = dict(
                soil=wet, hot=month, hot_streak=month, heavy_rain=1, frost=month
            )
    features, years = signal_features.enrich("01", 2024, 4, daily, water, modis)
    assert years == [2019, 2020, 2021, 2022, 2023]
    assert features == dict(
        frost=7,
        hot=10,
        hot_streak=4,
        heavy_rain=4,
        soil_mm=80,
        root_pct=80,
        root_anomaly=50,
        soil_anomaly=50,
        ndvi_anomaly=0.5,
        growth_anomaly=0.25,
    )
    for year in (2023, 2022):
        modis["01", year, 4]["pair_samples"] = 0
    assert signal_features.enrich("01", 2024, 4, daily, water, modis) == (
        features,
        [2019, 2020, 2021],
    )
    water["01", 2020, 4]["coverage"] = 69
    assert not signal_features.enrich("01", 2024, 4, daily, water, modis)[0]
    water["01", 2020, 4]["coverage"] = 90
    modis["01", 2020, 4]["pair_coverage"] = 69
    assert not signal_features.enrich("01", 2024, 4, daily, water, modis)[0]


def test_june_real_values_on_parcels_and_national_panel():
    data = signal_features.dataset("wheat", 6)
    row = next(r for r in data["rows"] if r["id"] == "wheat-28-2024")
    assert row["observed_through"] == "2024-04-30"
    assert row["ndvi_years"] == [2019, 2020, 2021, 2022, 2023]
    assert len(row["x"]) == len(signal_features.FULL) == 18
    assert row["x"]["frost"] == 2  # Frost only from March.
    assert row["x"]["heavy_rain"] == 1
    assert row["x"]["root_pct"] == 74.8667
    assert row["x"]["soil_mm"] == 93.862902
    assert row["x"]["soil_anomaly"] == 26.779977
    assert row["x"]["ndvi_anomaly"] == 0.020141
    assert row["site"] == "Villars"
    assert row["parcel"] == dict(parcel_ndvi=0.842988, parcel_ndmi=0.450867)
    assert row["lat"] == daily_signals.load()["sources"]["points"]["28"]["lat"]
    assert all("parcel_ndvi" not in r["x"] for r in data["rows"])


@pytest.mark.parametrize("panel", ["country", "pilot"])
def test_hidden_region_future_features_and_test_yields_cannot_fit_models(panel):
    pytest.importorskip("sklearn")
    data = signal_features.dataset("wheat", 6)

    def simulate():
        return signal_models.replay("wheat", 6, data, panel, "24", 2024)

    predictions, audit = simulate()
    assert predictions and len(audit["models"]) == len(signal_features.PANELS[panel])
    assert not set(audit["train_departments"]).intersection(backtest.REGIONS["24"])
    assert audit["last_year"] == 2022
    for row in data["rows"]:
        local = row["department"] in backtest.REGIONS["24"]
        if row["eligible"] and (local or row["year"] >= 2023):
            row["y"] = 1 - row["y"]
            row["notice"] = "2030-07-01"
            if not (local and row["year"] == 2024):
                row["x"] = {key: 999.0 for key in row["x"]}
                if row["pilot"]:
                    row["parcel"] = {key: -0.999 for key in row["parcel"]}
    changed, second = simulate()
    assert audit == second
    for a, b in zip(predictions, changed, strict=True):
        assert a["actual"] != b["actual"]
        assert a["predictions"] == b["predictions"]
        assert a["frequency"] == b["frequency"]


def test_no_filling_missing_scene_from_a_future_month():
    data = signal_features.dataset("wheat", 6)
    for r in data["rows"]:
        if r["department"] in backtest.REGIONS["24"] and r["year"] == 2024:
            r["pilot"] = False
    rows, audit = signal_models.replay("wheat", 6, data, "pilot", "24", 2024)
    assert rows == [] and audit["error"]
    assert audit["test_reasons"]["parcel"] >= 1
