"""Audit the daily SYNOP series independently from the wine forecasts."""

import json
from datetime import UTC, date, datetime, timedelta
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import risk_weather as daily
from orbitrisk.catalog import risk_weather_build, wine_calendar


def _samples(start: datetime):
    return {
        start + timedelta(hours=i * 3): dict(
            t="272.85" if i == 0 else "303.15", rr3="1", rr6="8", rr24="20"
        )
        for i in range(9)
    }


def test_complete_days_count_disjoint_rain_intervals_and_temperature_at_midnight():
    start = datetime(2021, 3, 31, tzinfo=UTC)
    samples = _samples(start)
    samples[start]["rr3"] = "99"  # belongs to the previous day
    samples[start + timedelta(days=1)].update(t="323.15", rr3="3")
    result = risk_weather_build._day(samples, start)
    assert result["date"] == "2021-03-31"
    assert (result["tmin_c"], result["tmax_c"]) == (-0.3, 30)
    assert result["temp_valid"] == result["rain_valid"] == 8
    assert result["rain_mm"] == 10 and not result["rain_longer_hours"]
    samples[start + timedelta(hours=3)]["rr3"] = "mq"
    samples[start + timedelta(hours=15)]["rr3"] = "-0.1"
    result = risk_weather_build._day(samples, start)
    assert result["rain_longer_hours"] == {"2021-03-31T06:00:00+00:00": 6}
    assert result["rain_traces"] == 1
    assert result["rain_mm"] == 15


def test_incomplete_measurements_are_missing_even_for_one_gap():
    start = datetime(2023, 4, 1, tzinfo=UTC)
    samples = _samples(start)
    samples[start]["t"] = "mq"
    result = risk_weather_build._day(samples, start)
    assert result["temp_valid"] == 7 and result["temp_missing_utc"] == [0]
    assert result["tmin_c"] is result["tmax_c"] is None
    assert result["rain_mm"] == 8
    del samples[start + timedelta(days=1)]
    incomplete = risk_weather_build._day(samples, start)
    assert incomplete["rain_mm"] is None and incomplete["rain_valid"] == 7
    assert incomplete["rain_gaps"] == ["2023-04-02T00:00:00+00:00"]


def test_earlier_forecast_never_sees_next_month_midnight(monkeypatch):
    data = daily.report()
    early = daily.project("07510", 2021, 5)
    later = daily.project("07510", 2021, 6)
    assert early["days"][-1]["date"] == later["days"][30]["date"] == "2021-03-31"
    assert early["days"][-1]["rain_mm"] is None and later["days"][30]["rain_mm"] is not None
    assert early["days"][-1]["tmin_c"] == later["days"][30]["tmin_c"]
    days = later["days"][:31]
    days[-1].update(rain_mm=900, rain_traces=8, rain_gaps=["future"], rain_longer_hours={"A": 1})
    source = {"2021-3": data["sources"]["2021-3"]}
    monkeypatch.setattr(
        daily, "report", lambda: data | dict(series={"07510-2021": days}, sources=source)
    )
    assert daily.project("07510", 2021, 5) == early
    days[-1]["date"] = "2021-04-01"
    with pytest.raises(ValueError, match="Calendrier"):
        daily.project("07510", 2021, 5)


def test_publication_never_uses_only_measurement_date():
    old = daily.project("07510", 2014, 5)
    assert old["sources"][0]["available"] == "2015-03-03"
    assert old["available"] == old["station_available"] == "2020-12-05"
    source = old["sources"][0]
    assert (
        daily._edition(source | dict(modified="2025-03-01T10:00:00+00:00"), 2014, 3) == "2025-03-01"
    )
    for patch in (dict(modified=None), dict(available="2014-03-30"), dict(observed_through="2021")):
        with pytest.raises(ValueError, match="Édition"):
            daily._edition(source | patch, 2014, 3)


@pytest.mark.parametrize(
    ("station", "year", "horizon"),
    [("7510", 2021, 8), ("07510", 2013, 5), ("07510", 2024, 9), ("07510", 2023, 5.0)],
)
def test_bad_keys_are_rejected(station, year, horizon):
    with pytest.raises(ValueError, match="inconnue"):
        daily.project(station, year, horizon)


def test_every_daily_series_matches_the_frozen_archive_editions():
    data = daily.report()
    assert len(data["series"]) == 504 and len(data["sources"]) == 48
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        records = json.loads(z.read("weather.json"))
    assert set(records) == set(data["series"])
    for key, record in records.items():
        days = data["series"][key]
        assert len(days) == 122
        for month in record["months"]:
            source = data["sources"][f"{record['year']}-{month['month']}"]
            assert source["sha256"] == month["source"]["sha256"]
            assert source["modified"] == month["source"]["modified"]
            in_month = [d for d in days if date.fromisoformat(d["date"]).month == month["month"]]
            assert sum(d["temp_valid"] for d in in_month) == month["temp_valid"]
            if all(d["temp_valid"] == 8 for d in in_month):
                assert [d["date"] for d in in_month if d["tmin_c"] < 0] == month["frost_dates"]
        for d in days:
            assert (d["rain_valid"] == 8) == (d["rain_mm"] is not None)
            assert (d["temp_valid"] == 8) == (d["tmin_c"] is not None and d["tmax_c"] is not None)
