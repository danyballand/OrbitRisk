"""Ranking must be frozen before examining the independent check campaign."""

import pytest

from orbitrisk.timeseries import selection_rules as rules


def fold(year, *, n=10, positive=3, best=0.1, other=0.15, released=None):
    sse = {k: other * n for k in rules.candidates("country")}
    sse.update({"forest.water": best * n, "frequency": 0.2 * n})
    return dict(
        year=year,
        region="24",
        month=6,
        panel="country",
        train_years=[year - 3, year - 2],
        last_year=year - 2,
        train_departments=["33"],
        test_departments=["33"],
        test_n=n,
        error=None,
        groups=[
            dict(n=n, positives=positive, undated=released is None, available_on=released, sse=sse)
        ],
    )


def choose(*folds):
    return rules.decide(list(folds), "country", "24", 2025, 6)


def test_control_cannot_rescue_the_runner_up_or_change_ranking():
    prior = [fold(2020), fold(2021)]
    reference = choose(*prior, fold(2023))
    assert reference["status"] == "issued" and reference["candidate"] == "forest.water"
    for loss in (0.2, 0.25):
        rejected = choose(*prior, fold(2023, best=loss, other=0))
        assert rejected["status"] == "unconfirmed"
        assert rejected["ranking"] == reference["ranking"]
        assert rejected["candidate"] == reference["candidate"]
        assert rejected["rank_years"] == [2020, 2021]
        assert rejected["check_year"] == 2023


def test_cutoffs_and_known_late_publications_are_applied_before_selecting_control():
    earlier = [fold(2019), fold(2020), fold(2021)]
    decision = choose(
        *earlier,
        fold(2022, released="2025-06-01"),
        fold(2023, released="2025-06-02"),
        fold(2024),
        fold(2025),
        fold(2026),
    )
    assert decision == dict(choose(*earlier, fold(2022, released="2025-06-01")), late=10)
    assert decision["check_year"] == 2022 and decision["undated"] == 30
    assert decision["rank_n"] == 30


def test_pooled_gain_alone_is_not_enough_and_ties_are_stable():
    large = fold(2019, n=60, best=0)
    small = [fold(y, best=0.25) for y in [2020, 2021]]
    decision = choose(large, *small, fold(2022))
    assert decision["ranking"][0]["gain"] == pytest.approx(0.1375)
    assert decision["ranking"][0]["wins"] == 1
    assert decision["status"] == "weak"
    assert (
        choose(fold(2019, best=0.15), fold(2020, best=0.15), fold(2021))["candidate"]
        == "logit.base"
    )
    equal = choose(*(fold(y, best=0.2, other=0.2) for y in (2019, 2020, 2021)))
    assert equal["status"] == "weak"


def test_minimum_history_and_class_support():
    assert choose()["candidate"] is None
    assert choose(fold(2020), fold(2021))["status"] == "insufficient"
    for positive in (1, 9):
        assert (
            choose(fold(2019, positive=positive), fold(2020, positive=positive), fold(2021))[
                "status"
            ]
            == "insufficient"
        )
    assert choose(fold(2019, n=9), fold(2020), fold(2021))["status"] == "insufficient"
    assert choose(fold(2019), fold(2020), fold(2021, n=4))["status"] == "insufficient"
    assert choose(fold(2019), fold(2020), fold(2021, n=5))["status"] == "issued"


def test_cross_region_and_future_contamination_or_broken_folds_fail_closed():
    for change in (
        dict(train_departments=["28"]),
        dict(test_departments=["28"]),
        dict(region="75"),
        dict(panel="pilot"),
        dict(month=5),
        dict(train_years=[2021]),
        dict(last_year=2021),
        dict(test_n=1),
        dict(error="no model"),
    ):
        with pytest.raises(ValueError):
            choose(dict(fold(2022), **change))
    with pytest.raises(ValueError):
        choose(fold(2022), fold(2022))
    broken = fold(2022)
    broken["groups"][0]["sse"]["logit.water"] = float("nan")
    with pytest.raises(ValueError):
        choose(broken)
