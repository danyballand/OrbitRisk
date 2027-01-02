"""Station contrasts keep only common days and earlier, published campaigns."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from orbitrisk.catalog.preharvest import Archive
from orbitrisk.timeseries import preharvest
from orbitrisk.timeseries.season_climate import COLUMNS, Climate


def _spring(year):
    start = date(year, 3, 1)
    target = year == 2017
    return dict(
        year=year,
        station="site",
        horizon=5,
        available=f"{year}-04-02",
        days=[
            dict(
                date=(start + timedelta(days=i)).isoformat(),
                tmin_c=0.0 if target else -1.0,
                tmax_c=10.0 if target else 5.0,
                temp_valid=8,
                rain_mm=None if i == 30 else (0.5 if target else 1.0),
                rain_valid=0 if i == 30 else 8,
            )
            for i in range(31)
        ],
    )


@pytest.fixture
def windows():
    return {y: _spring(y) for y in range(2014, 2019)}


def _climate(windows):
    return Climate(
        SimpleNamespace(
            sites={"33": {"station": "site"}},
            raw=lambda code, year, horizon: windows[year],
        )
    )


def test_physical_contrasts_use_the_same_days_for_each_pair(windows):
    windows[2017]["days"][5].update(rain_mm=None, rain_valid=0)
    windows[2017]["days"][6].update(rain_mm=90)
    windows[2017]["days"][7].update(tmin_c=None, tmax_c=None, temp_valid=0)
    for y in (2014, 2015, 2016):
        windows[y]["days"][5].update(rain_mm=200)
        windows[y]["days"][6].update(rain_mm=None, rain_valid=0)
        windows[y]["days"][7].update(tmin_c=-40)
    windows[2014]["days"][8].update(tmin_c=None, tmax_c=None, temp_valid=0)
    result = _climate(windows).features("33", 2017, date(2017, 5, 1))
    assert result["years"] == [2014, 2015, 2016]
    assert [r["temp_days"] for r in result["comparisons"]] == [29, 30, 30]
    assert [r["rain_days"] for r in result["comparisons"]] == [28, 28, 28]
    assert result["x"] == pytest.approx(
        dict(temp_anomaly_c=3, rain_anomaly_mm=-14, frost_anomaly_days=-89 / 3, dry_anomaly_days=28)
    )


def test_publication_day_and_cached_seasons_cannot_leak(windows):
    windows[2015]["available"] = "2018-05-01"
    del windows[2018]
    archive = _climate(windows)
    # A later fit can use the delayed edition, but only springs before 2017.
    late = archive.features("33", 2017, date(2019, 5, 1))
    assert late["years"] == [2014, 2015, 2016]
    assert late["available"] == "2018-05-01"
    assert archive.features("33", 2017, date(2018, 5, 1)) is None
    assert archive.features("33", 2017, date(2017, 5, 1)) is None
    late["comparisons"][0]["year"] = 2050
    assert archive.features("33", 2017, date(2019, 5, 1))["years"] == [2014, 2015, 2016]


def test_hidden_current_spring_and_short_history(windows):
    windows[2017]["available"] = "2017-05-01"
    archive = _climate(windows)
    assert archive.features("33", 2017, date(2017, 5, 1)) is None
    assert archive.features("33", 2017, date(2018, 5, 1))
    assert archive.features("33", 2016, date(2018, 5, 1)) is None


@pytest.mark.parametrize("year", [2014, 2017])
@pytest.mark.parametrize(
    "missing",
    [dict(tmin_c=None, tmax_c=None, temp_valid=0), dict(rain_mm=None, rain_valid=0)],
)
def test_incomplete_spring_cannot_enter_either_side(windows, year, missing):
    for day in windows[year]["days"][:2]:
        day.update(missing)
    assert _climate(windows).features("33", 2017, date(2017, 5, 1)) is None
    later = _climate(windows).features("33", 2018, date(2018, 5, 1))
    assert len(later["years"]) == 3 and year not in later["years"]


def test_reject_invalid_issue_and_raw_metadata(windows):
    for cutoff in (date(2016, 5, 1), date(2017, 5, 2), date(2017, 8, 1)):
        with pytest.raises(ValueError):
            _climate(windows).features("33", 2017, cutoff)
    for patch in (
        {"station": "other"},
        {"horizon": 7},
        {"year": 2018},
        {"available": "2017-03-30"},
    ):
        with pytest.raises(ValueError):
            _climate(windows | {2017: windows[2017] | patch}).features("33", 2017, date(2017, 5, 1))
    windows[2017]["days"][-1].update(rain_mm=0, rain_valid=8)
    with pytest.raises(ValueError):
        _climate(windows).features("33", 2017, date(2017, 5, 1))


def test_real_archive_cutoffs_and_publication_dates():
    climate = Climate(Archive())
    # The archived station coordinates were published in December 2020.
    assert climate.features("33", 2020, date(2020, 7, 1)) is None
    for month, through in ((5, "03-31"), (6, "04-30"), (7, "05-31")):
        result = climate.features("33", 2025, date(2025, month, 1))
        assert result["through"] == f"2025-{through}"
        assert (
            result["rain_through"]
            == (date.fromisoformat(result["through"]) - timedelta(days=1)).isoformat()
        )
        assert list(result["x"]) == COLUMNS
        assert set(result["water"]) == set(preharvest.WATER)
        assert (
            result["water"]
            == preharvest.weather(climate.archive.raw("33", 2025, month), date(2025, month, 1))["x"]
        )
        assert result["available"] < date(2025, month, 1).isoformat()
    assert result["station"] == "07510"
    assert result["years"] == list(range(2014, 2025))
    assert result["x"]["temp_anomaly_c"] == pytest.approx(0.7080503)
    assert result["x"]["rain_anomaly_mm"] == pytest.approx(-18.2545455)
