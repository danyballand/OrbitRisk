"""Hold out each source independently and check the seasonal time axis."""

import json
from datetime import date
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import spring
from orbitrisk.timeseries.spring import features, project

ISSUE = date(2025, 7, 1)


@pytest.fixture
def raw():
    with ZipFile(spring.SNAPSHOT) as z:
        sites = json.loads(z.read("observations.json"))
    return next(s for s in sites if s["code"] == "33")["seasons"][-1]


@pytest.mark.parametrize("late", [None, "2025-07-01", "2025-07-02"])
def test_latest_weather_source_controls_even_complete_months(raw, late):
    raw["weather"]["months"][0]["sources"][0]["available"] = late
    row = project(raw, ISSUE)
    assert row["rain_mm"] is None and row["months"][-1]["temp_c"] is None
    assert row["ndvi_slope"] is not None
    for panel in ["weather", "satellite"]:
        assert not features(row, panel)[0]


@pytest.mark.parametrize("months", [{3, 4}, {5}])
def test_satellite_abstention_keeps_weather(raw, months):
    for m in raw["months"]:
        if m["month"] in months:
            for shot in m["shots"]:
                shot.update(available="2025-07-01", ndvi=42)
    row = project(raw, ISSUE)
    assert row["ndvi_slope"] is row["ndmi_slope"] is None
    assert not features(row, "satellite")[0] and features(row, "weather")[0]
    assert not features(row, "weather", strict=True)[0]
    for m in row["months"]:
        if m["month"] in months:
            assert m["count"] == 0
            assert all(s["key"] is None and s["ndvi"] is None for s in m["shots"])


def test_use_mean_acquisition_days_and_skip_cloudy_month(raw):
    for m in raw["months"]:
        for shot in m["shots"]:
            day = 10 if shot["half"] == 1 else 20
            shot.update(
                date=f"2025-0{m['month']}-{day}",
                available="2025-06-01",
                status="ok",
                ndvi=0.1 if m["month"] == 3 else 0.6,
            )
            if m["month"] == 4 or (m["month"] == 5 and day == 20):
                shot.update(status="cloudy")
    row = project(raw, ISSUE)
    assert [r["count"] for r in row["months"]] == [2, 0, 1]
    # March 15 to May 10 is 56 days.
    assert row["ndvi_slope"] == round(0.5 * 30 / 56, 6)
    assert features(row, "satellite")[0]["ndvi"] == 0.6
    raw["months"][0]["shots"][0]["date"] = "2025-03-16"
    with pytest.raises(ValueError, match="quinzaine"):
        project(raw, ISSUE)
