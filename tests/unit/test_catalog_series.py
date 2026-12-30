from datetime import date

import pytest

from orbitrisk.timeseries.catalog import observations, summarize


def test_seasonal_gaps_and_reference():
    months = {date(y, m, 1): float(y - 2019) for y in range(2019, 2023) for m in range(1, 13)}
    del months[date(2020, 2, 1)]
    annual, monthly = observations(date(2019, 1, 1), date(2022, 12, 31), months, "RR")
    assert [p["value"] for p in annual["points"]] == [0, None, 24, 36]
    assert annual["slope"] == pytest.approx(12)
    assert annual["missing"] == monthly["missing"] == 1
    assert annual["points"][1]["count"] == 11
    assert monthly["points"][1]["anomaly"] == pytest.approx(-5 / 3)
    assert monthly["points"][13]["anomaly"] is None


def test_weighted_temperature_and_daily_gap():
    values = {date(2020, m, 1): float(m == 2) for m in range(1, 13)}
    years, _ = observations(date(2020, 1, 1), date(2020, 12, 31), values, "TM")
    assert years["points"][0]["value"] == pytest.approx(29 / 366)
    assert years["slope"] is None
    (daily,) = observations(date(2020, 2, 28), date(2020, 3, 1), values, None)
    assert [p["value"] for p in daily["points"]] == [None, None, 0]
    assert summarize([], "frame")["points"] == []
