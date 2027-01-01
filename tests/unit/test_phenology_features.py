"""Calendar boundaries, quality gaps and the thermal time snapshot."""

import gzip
import json

import pytest

from orbitrisk.catalog import degree_days
from orbitrisk.timeseries import phenology_features as features


def test_daily_degree_days_include_leap_day_and_clip_negative_days_before_summing():
    cold = {f"202402{i:02d}": -10 for i in range(1, 29)}
    data = {"T2M_MIN": {**cold, "20240229": 4}, "T2M_MAX": {**cold, "20240229": 20}}
    assert degree_days.monthly(data, 2024, 2) == [12, 7, 6, 2]
    data["T2M_MAX"]["20240229"] = 0
    with pytest.raises(ValueError):
        degree_days.monthly(data, 2024, 2)


def test_degree_day_snapshot_rejects_different_sources_and_nonmonotonic_totals():
    raw = json.loads(gzip.decompress(degree_days.SNAPSHOT.read_bytes()))
    assert len(raw["totals"]) == 96 and len(raw["totals"]["28"]) == 17 * 6
    with pytest.raises(ValueError):
        degree_days.decode(json.dumps(dict(raw, daily_sha256="changed")).encode())
    raw["totals"]["28"][0] = [0, 1, 2, 3]
    with pytest.raises(ValueError):
        degree_days.decode(json.dumps(raw).encode())


def test_trajectory_does_not_interpolate_a_gap_or_look_ahead():
    def observation(value):
        return dict(ndvi=value, coverage=100, samples=12)

    table = {("28", y, m): observation(0.5) for y in range(2009, 2015) for m in range(1, 6)}
    table["28", 2013, 1] = observation(0.4)
    table["28", 2013, 2]["coverage"] = 50
    table["28", 2013, 3] = observation(0.6)
    table["28", 2013, 4] = observation(0.7)
    series, x = features.vegetation(table, "28", 2013, 4, 3)
    assert [s["active"] for s in series] == [False, False, True, True]
    assert series[1]["ndvi"] is None and series[1]["normal"] == 0.5
    assert x["ndvi_slope"] == pytest.approx(0.1)
    assert x["ndvi_level"] == 0.2 and x["ndvi_min"] == -0.1
    assert x["ndvi_mean"] == pytest.approx(0.066667)
    table["28", 2013, 5]["ndvi"] = 0.95
    table["28", 2014, 2]["ndvi"] = 0.92
    assert features.vegetation(table, "28", 2013, 4, 3) == (series, x)
    for y in (2009, 2010):
        table["28", y, 4]["samples"] = 9
    series, x = features.vegetation(table, "28", 2013, 4, 3)
    assert series[-1]["normal"] is None and series[-1]["years"] == 2
    assert x == {}


def test_preseason_context_and_daily_heat_only_use_the_elapsed_months():
    data = {
        ("28", y, m): dict(heat=[20, 15, 14, 10], water=10, temp=10, rain=10, deficit=0, frost=0)
        for y in range(2009, 2016)
        for m in range(1, 7)
    }
    data["28", 2014, 4].update(heat=[60, 50, 48, 40], water=25, rain=80)
    data["28", 2014, 3].update(rain=5)
    before = features.climate(data, "28", 2014, 3, 4, 10)
    assert before["early_rain"] == -5
    assert before["heat"] is None and all(before[k] is None for k in features.WINDOW)
    assert features.fields("wine", 5)["calendar"] == features.CONTEXT
    after = features.climate(data, "28", 2014, 5, 4, 10)
    assert after["heat"] == 50 and after["heat_anomaly"] == 30
    assert after["water_anomaly"] == 7.5 and after["rain_anomaly"] == 70
    data["28", 2014, 6].update(water=-999, rain=500)
    data["28", 2015, 4].update(water=0, rain=0)
    assert after == features.climate(data, "28", 2014, 5, 4, 10)
    del data["28", 2009, 4]
    assert not features.climate(data, "28", 2014, 5, 4, 10)
