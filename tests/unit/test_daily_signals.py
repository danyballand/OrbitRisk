"""Daily POWER checks use synthetic calendars and the shipped offline edition."""

import gzip
import json
from datetime import date, timedelta

import pytest

from orbitrisk.catalog import daily_signals as daily


@pytest.fixture
def payload(monkeypatch):
    monkeypatch.setattr(daily, "YEARS", range(2020, 2022))
    days = [(date(2020, 1, 1) + timedelta(days=n)).strftime("%Y%m%d") for n in range(731)]
    base = dict(T2M_MIN=0, T2M_MAX=29.99, PRECTOTCORR=19.99, GWETROOT=0.5)
    series = {key: dict.fromkeys(days, value) for key, value in base.items()}
    for day in ("20200228", "20200229", "20200301", "20200302", "20200304"):
        series["T2M_MAX"][day] = 30
    series["T2M_MIN"]["20200229"] = -0.01
    series["GWETROOT"]["20200229"] = 1
    series["PRECTOTCORR"]["20200229"] = 20
    return dict(
        header=dict(
            time_standard="UTC",
            sources=["MERRA2", "POWER"],
            start="20200101",
            end="20211231",
            fill_value=-999,
        ),
        geometry=dict(coordinates=[1.404, 48.449, 125]),
        parameters={key: dict(units=unit) for key, unit in daily.UNITS.items()},
        properties=dict(parameter=series),
    )


def summarize(payload):
    return daily.aggregate(json.dumps(payload).encode(), "28", 48.449, 1.40365)


def test_hot_runs_cross_months_and_reset_each_year_without_leaking_later_days(payload):
    rows = summarize(payload)
    assert len(rows) == 12
    assert rows[1] == dict(
        year=2020,
        month=2,
        department="28",
        hot=2,
        frost=1,
        heavy_rain=1,
        hot_streak=2,
        soil=round(15 / 29, 6),
    )
    assert rows[2]["hot"] == 3
    assert rows[2]["hot_streak"] == rows[5]["hot_streak"] == 4
    assert rows[6]["hot_streak"] == 0
    payload["properties"]["parameter"]["T2M_MAX"]["20200301"] = 10
    assert summarize(payload)[:2] == rows[:2]
    assert summarize(payload)[2]["hot_streak"] == 2


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["properties"]["parameter"]["T2M_MIN"].pop("20200229"),
        lambda d: d["properties"]["parameter"]["T2M_MAX"].update({"20200229": -4}),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].update({"20200229": -0.1}),
        lambda d: d["properties"]["parameter"]["GWETROOT"].update({"20200229": -999}),
        lambda d: d["properties"]["parameter"]["GWETROOT"].update({"20200229": 1.01}),
        lambda d: d["properties"]["parameter"]["T2M_MIN"].update({"20200229": float("nan")}),
        lambda d: d["parameters"]["T2M_MIN"].update(units="K"),
        lambda d: d["header"].update(time_standard="LST"),
        lambda d: d["geometry"].update(coordinates=[2, 48]),
    ],
)
def test_incomplete_or_inconsistent_daily_inputs_are_not_imputed(payload, change):
    change(payload)
    with pytest.raises(ValueError, match="28"):
        summarize(payload)


def test_cache_pins_raw_source_while_summary_ignores_service_duration(
    monkeypatch, tmp_path, payload
):
    monkeypatch.setattr(daily, "ROOT", tmp_path)
    monkeypatch.setattr(daily.world_weather, "_download", lambda *_: json.dumps(payload).encode())
    args = ("28", 48.449, 1.40365)
    a = daily._collect(*args)
    (path,) = tmp_path.iterdir()
    payload.update(times={"process": 0.1})
    path.write_bytes(gzip.compress(json.dumps(payload).encode()))
    with pytest.raises(ValueError, match="empreinte"):
        daily._collect(*args)
    path.unlink()
    assert daily._collect(*args) == a


def test_pinned_metropolitan_panel_complete_and_monthly_boundaries():
    report = daily.load()
    assert len(report["rows"]) == 96 * 17 * 6
    assert len(report["sources"]["points"]) == 96
    rows = [r for r in report["rows"] if r["department"] == "28" and r["year"] == 2024]
    assert rows[3]["soil"] == 0.748667
    assert sum(r["frost"] for r in rows[:4]) == 21
    assert sum(r["heavy_rain"] for r in rows[:4]) == 1
    data = json.loads(gzip.decompress(daily.SNAPSHOT.read_bytes()))
    data["rows"].append(data["rows"][0])
    with pytest.raises(ValueError, match="dupliquée"):
        daily.decode(json.dumps(data).encode())
