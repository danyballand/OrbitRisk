import json

import pytest

from orbitrisk.catalog.climate import DATES, FIELDS, prepare
from orbitrisk.timeseries.climate import associations, summarize


def test_daily_to_monthly():
    daily = {k: [0.2] * len(DATES) for k in FIELDS}
    daily["time"] = DATES.strftime("%Y-%m-%d").tolist()

    def read():
        return prepare(json.dumps(dict(latitude=45, longitude=0, daily=daily)).encode(), 45, 0)

    months = read()["months"]
    assert len(months) == 420
    assert months[13]["rain"] == pytest.approx(5.8)
    assert months[0]["soil"] == pytest.approx(200)
    daily[FIELDS[1]][-1] = None
    with pytest.raises(ValueError, match="Incomplete weather"):
        read()
    daily["time"].pop()
    with pytest.raises(ValueError, match="calendar"):
        read()


def test_reference_by_month_excludes_following_years():
    months = [dict(soil=100 + i % 12, temp=10, rain=20, et=15) for i in range(420)]
    months[-11].update(temp=20, soil=98)
    assert len(summarize(months, 1991, 2025)) == 35
    rows = summarize(months, 2024, 2025)
    assert rows[0]["dry"] == 0
    assert rows[1]["dry"] == 1
    assert rows[1]["peak"] == 3
    assert rows[1]["temp"] == pytest.approx(10 + 280 / 365)
    assert rows[1]["balance"] == 60
    assert rows[1]["rain"] == 240
    for years in ((1990, 2020), (2020, 2020), (2016, 2026)):
        with pytest.raises(ValueError):
            summarize(months, *years)


def test_matching_years_and_undefined_correlations():
    rows = [dict(year=2016, dry=0)] + [
        dict(year=2017 + i, dry=i, water=5 - i, vegetation=1, built=i) for i in range(5)
    ]
    assert associations(rows[:-1])["water"] is None
    r = associations(rows)
    assert r["years"] == list(range(2017, 2022))
    assert r["water"] == pytest.approx(-1)
    assert r["built"] == pytest.approx(1)
    assert r["vegetation"] is None
