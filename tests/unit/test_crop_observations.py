"""Recompute crop features and targets from the pinned source tables."""

import math
from datetime import date
from statistics import fmean

import pytest

from orbitrisk.catalog import crop_observations as crops
from orbitrisk.catalog import harvest, training
from orbitrisk.timeseries import fields, signal_features


@pytest.fixture(scope="module")
def grid():
    records = crops.observations()
    indexed = {(r["crop"], r["department"], r["year"]): r for r in records}
    assert len(records) == len(indexed) == 5760
    return indexed


def test_grid_keeps_missing_targets_separate_from_incomplete_features(grid):
    assert crops.CROPS == harvest.LABELS
    assert len(crops.WEATHER) == 12
    assert set(crops.WEATHER) < set(crops.FEATURES)
    assert len(crops.FEATURES) == len(crops.LABELS) == 21
    assert sum(bool(row["reason"]) for row in grid.values()) == 70
    data, _ = harvest.load()
    observed = {(r.crop, r.department, r.year): r for r in data.records}
    for crop in crops.CROPS:
        for code in harvest.DEPARTMENTS:
            for year in range(2014, 2026):
                row = grid[crop, code, year]
                assert row["name"] and row["region"] == fields.REGIONS[code]
                x = row["features"]
                assert tuple(x) == crops.FEATURES
                assert all(math.isfinite(v) for v in x.values() if v is not None)
                assert bool(row["reason"]) == (None in x.values())
                before = observed.get((crop, code, year - 2))
                assert row["reference_ha"] == (before.area if before else None)
                current = observed.get((crop, code, year))
                assert row["area_ha"] == (current.area if current else None)
                past = [observed.get((crop, code, y)) for y in range(year - 5, year)]
                yields = [r.yield_ha for r in past if r and r.yield_ha is not None]
                if not current or current.yield_ha is None or len(yields) < 5 or not sum(yields):
                    assert row["actual"] is row["change_pct"] is None
                else:
                    change = 100 * (current.yield_ha / fmean(yields) - 1)
                    assert row["change_pct"] == pytest.approx(change)
                    assert row["actual"] == int(change <= -10 or math.isclose(change, -10))
    missing = grid["wine", "08", 2024]
    assert missing["reference_ha"] == 1.3
    assert missing["area_ha"] is missing["actual"] is missing["reason"] is None


def test_shared_inputs_are_independent_of_the_crop_and_its_outcome(grid):
    wine = grid["wine", "33", 2025]
    carrot = grid["carrot", "33", 2025]
    assert (wine["actual"], carrot["actual"]) == (1, 0)
    assert wine["features"] == carrot["features"]
    assert wine["features"] is not carrot["features"]
    assert {"year", "department", "area_ha", "reference_ha", "actual", "change_pct"}.isdisjoint(
        crops.FEATURES
    )


def test_local_departures_use_previous_five_springs_only(grid):
    code = "35"
    x = grid["wheat", code, 2024]["features"]
    weather = training.load().tables["weather"]
    daily, water = signal_features._tables()

    def departure(values):
        return pytest.approx(values[-1] - fmean(values[:-1]), abs=0.000001)

    years = range(2019, 2025)
    assert x["temp_anomaly"] == departure(
        [
            sum(days * weather[code, y, m]["temp"] for m, days in ((3, 31), (4, 30), (5, 31))) / 92
            for y in years
        ]
    )
    assert x["rain_anomaly"] == departure(
        [sum(weather[code, y, m]["rain"] for m in (3, 4, 5)) for y in years]
    )
    assert x["soil_anomaly"] == departure([water[code, y, 5]["soil_mm"] for y in years])
    assert x["soil_change_anomaly"] == departure(
        [water[code, y, 5]["soil_mm"] - water[code, y, 3]["soil_mm"] for y in years]
    )
    assert x["root_anomaly"] == pytest.approx(
        100 * (daily[code, 2024, 5]["soil"] - fmean(daily[code, y, 5]["soil"] for y in years[:-1])),
        abs=0.0001,
    )


def test_modis_uses_three_to_five_valid_pairs_and_preserves_partial_measurements(grid):
    early = grid["potato", "05", 2014]
    assert "MODIS" in early["reason"]
    assert early["features"]["ndvi"] is not None
    assert early["features"]["ndvi_anomaly"] is None
    next_year = grid["potato", "05", 2015]
    assert next_year["reason"] is None
    ndvi = training.load().tables["ndvi"]
    for field, column in (("ndvi_anomaly", "ndvi"), ("growth_anomaly", "delta")):
        previous = fmean(ndvi["05", y, 5][column] for y in (2011, 2012, 2014))
        expected = ndvi["05", 2015, 5][column] - previous
        assert next_year["features"][field] == pytest.approx(expected, abs=0.000001)
    assert grid["potato", "05", 2018]["features"]["ndvi"] is None


def test_inputs_ignore_june_and_later_editions_of_area_at_the_cutoff(monkeypatch, grid):
    daily, water = signal_features._tables()
    for table in (daily, water, training.load().tables["weather"], training.load().tables["ndvi"]):
        for y, m in ((2024, 6), (2025, 5)):
            monkeypatch.setitem(table, ("33", y, m), {})
    assert crops._features("33", 2024) == (grid["wine", "33", 2024]["features"], None)
    data, _ = harvest.load()
    key = next(r.source for r in data.records if r.crop == "wine" and r.year == 2022)
    late = data.sources[key].model_copy(update={"published": date(2024, 7, 1)})
    monkeypatch.setitem(data.sources, key, late)
    monkeypatch.setattr(crops, "YEARS", range(2024, 2025))
    row = next(r for r in crops.observations() if r["crop"] == "wine" and r["department"] == "33")
    assert row == grid["wine", "33", 2024] | {"reference_ha": None}


def test_missing_soil_or_rain_history_is_never_imputed(monkeypatch):
    _, water = signal_features._tables()
    monkeypatch.setitem(water["40", 2020, 3], "coverage", 69.99)
    monkeypatch.setitem(training.load().tables["weather"]["40", 2017, 4], "rain", None)
    x, reason = crops._features("40", 2022)
    assert "eau du sol" in reason and "météo" in reason
    assert x["soil_change_anomaly"] is x["rain_anomaly"] is None
    assert x["rain_mm"] is not None and x["soil_mm"] is not None
    assert x["soil_anomaly"] == pytest.approx(-30.451644)
