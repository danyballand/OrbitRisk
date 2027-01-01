"""Thresholds, complete windows, abstentions and dates on the spring replay."""

from copy import deepcopy
from datetime import date, timedelta

import pytest

from orbitrisk.timeseries import wine_hazards as hazards
from orbitrisk.timeseries import wine_risks as risks


def _spring():
    days = [
        dict(
            date=(date(2023, 3, 1) + timedelta(days=i)).isoformat(),
            tmin_c=0.0,
            tmax_c=29.99,
            rain_mm=1.0,
            temp_valid=8,
            rain_valid=8,
        )
        for i in range(61)
    ]
    days[-1].update(rain_mm=None, rain_valid=0)
    return dict(station="sample", year=2023, horizon=6, days=days)


def test_season_boundaries_and_true_compound_exposure():
    raw = _spring()
    days = raw["days"]
    # One spell crossing into April. The hot day at the start is counted too.
    for i in range(29, 34):
        days[i].update(tmax_c=30, rain_mm=0.99)
    days[30]["tmin_c"] = -0.01
    days[31]["tmin_c"] = -0.01
    days[40]["rain_mm"] = 20
    days[41]["rain_mm"] = 19.99
    days[-1]["tmax_c"] = 31
    row = hazards.measure(raw)["observed"]
    assert row["x"] == dict(
        frost_days=2,
        late_frost=1,
        heat_days=6,
        heat_spell=5,
        dry_days=5,
        dry_spell=5,
        hot_dry_days=5,
        heavy_days=1,
        peak5_mm=42.99,
    )
    assert row["dates"]["rain"] == ["2023-04-10"]
    assert (row["dry_start"], row["dry_end"]) == ("2023-03-30", "2023-04-03")
    assert (row["rain_start"], row["rain_end"]) == ("2023-04-07", "2023-04-11")
    assert row["rain_through"] == "2023-04-29" and row["through"] == "2023-04-30"
    assert row["temp_pct"] == row["rain_pct"] == 100
    assert "hot_dry_days" not in set(hazards.MODELS["no_heat"] + hazards.MODELS["no_dry"])


def test_a_gap_breaks_spells_and_invalidates_five_day_totals():
    raw = _spring()
    days = raw["days"]
    for i in range(10, 19):
        days[i].update(rain_mm=0, tmax_c=31)
    days[14].update(rain_mm=None, rain_valid=6, temp_valid=6, tmax_c=None, tmin_c=None)
    days[29]["rain_mm"] = 20
    days[30].update(rain_mm=None, rain_valid=5)
    days[31]["rain_mm"] = 22
    sample = hazards.measure(raw)["observed"]
    assert sample["x"]["dry_spell"] == sample["x"]["heat_spell"] == 4
    assert sample["x"]["hot_dry_days"] == 0 and sample["x"]["peak5_mm"] == 26
    assert sample["dry_start"] == days[10]["date"]
    days[2].update(rain_mm=None, rain_valid=7)
    assert hazards.measure(raw)["rain_pct"] == 95
    assert hazards.measure(raw)["observed"] is not None
    days[3].update(rain_mm=None, rain_valid=6)
    assert hazards.measure(raw)["observed"] is None


def test_incomplete_or_forward_looking_days_rejected():
    raw = _spring()
    for change in (
        dict(rain_mm=float("nan")),
        dict(tmin_c=40),
        dict(date="2023-03-02"),
        dict(rain_mm=-0.1),
        dict(temp_valid=7),
    ):
        broken = deepcopy(raw)
        broken["days"][0].update(change)
        with pytest.raises(ValueError):
            hazards.measure(broken)
    raw["days"][-1].update(rain_mm=10, rain_valid=8)
    with pytest.raises(ValueError, match="mois suivant"):
        hazards.measure(raw)


def test_missing_outcomes_are_not_treated_as_negative_harvests():
    a = dict(
        department="33",
        year=2021,
        station="x",
        horizon=8,
        actual=1,
        probabilities=dict.fromkeys(hazards.MODELS, 0.2),
    )
    b = a | dict(department="17", actual=None)
    c = a | dict(department="16", actual=0, probabilities=None)
    stats = risks.score([a, b, c])
    assert (stats["issued"], stats["n"], stats["positives"]) == (2, 1, 1)
    assert stats["brier"]["multi"] == pytest.approx(0.64)
    assert risks.score([b, c])["brier"]["multi"] is None
    with pytest.raises(ValueError):
        risks.score([a, a])
    with pytest.raises(ValueError):
        risks.score([a, b | dict(horizon=7)])
