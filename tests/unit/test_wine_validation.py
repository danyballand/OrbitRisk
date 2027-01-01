"""Cross-check paired scoring, annual error decomposition and forecast alignment."""

from statistics import mean

import pytest

from orbitrisk.catalog import wine_calibration, wine_models
from orbitrisk.timeseries import wine_validation as validation


def _case(year, station, p, actual):
    return dict(
        year=year, station=station, horizon=7, actual=actual, **dict.fromkeys(validation.MODELS, p)
    )


def test_level_and_local_error_are_separated_before_pooling():
    cases = [
        _case(2024, "A", 0.6, 1),
        _case(2024, "A", 0.2, 0),
        _case(2024, "B", 0, 0),
        _case(2025, "A", 1, 0),
        _case(2025, "A", 0.8, 1),
        _case(2025, "C", 1, None),
        _case(2024, "D", None, 1) | dict(raw=0.6),
        _case(2025, "E", None, None),
        _case(2024, "F", 1, 1) | dict(horizon=8),
    ]
    stats = validation.evaluate(cases, 7)
    assert (stats["total"], stats["issued"], stats["predicted"], stats["n"]) == (8, 7, 6, 5)
    assert stats["station_years"] == 3
    assert stats["observed"] == 2 / 5
    for m in stats["methods"].values():
        assert m["within_year_auc"] == pytest.approx(2 / 3)
        assert (m["tp_50"], m["fp_50"]) == (2, 1)
        assert m["station_brier"] == pytest.approx(mean([0.1, 0, 0.52]))
        assert m["bias"] == pytest.approx(0.12)
        assert m["level_error"] == pytest.approx((3 * (0.2 / 3) ** 2 + 2 * 0.4**2) / 5)
        assert m["brier"] == pytest.approx(mean([0.16, 0.04, 0, 1, 0.04]))
        assert m["local_error"] + m["level_error"] == pytest.approx(m["brier"])
        assert [b["n"] for b in m["bins"]] == [1, 1, 0, 1, 2]
        assert m["bins"][2]["observed"] is None


def test_no_pair_or_no_verifiable_calibration_is_not_a_zero_score():
    cases = [_case(2024, "A", 0.4, 1), _case(2025, "B", 0.4, 0)]
    assert validation.evaluate(cases, 7)["methods"]["raw"]["within_year_auc"] is None
    stats = validation.evaluate(cases, 5)
    assert stats["observed"] is None
    assert all(v is None for k, v in stats["methods"]["raw"].items() if k != "bins")


def _gironde():
    site = next(s for s in wine_models.report()["sites"] if s["code"] == "33")
    rows = [
        r
        for r in validation.rows(wine_calibration.report()["sites"])
        if r["department"] == "33" and r["raw"] is not None
    ]
    return site, rows


@pytest.mark.parametrize(
    "change",
    [
        {"as_of": "2025-07-02"},
        {"history_available": "2025-07-01"},
        {"history_years": [2021, 2024]},
        {"weight": 1.5},
        {"raw": 1.0},
        {"region": "94"},
        {"network": None},
        {"blended": 0.0},
        {"reason": "abstention"},
    ],
)
def test_bad_issue_cannot_enter_the_report(change):
    s, rows = _gironde()
    i = next(i for i, r in enumerate(rows) if r["as_of"] == "2025-07-01")
    rows[i].update(change)
    with pytest.raises(ValueError):
        validation.align(dict(sites=[s]), rows)


def test_missing_extra_or_duplicate_forecasts_are_rejected():
    s, rows = _gironde()
    for incorrect in (rows[:-1], [*rows, rows[0]], [*rows, rows[0] | dict(department="75")]):
        with pytest.raises(ValueError):
            validation.align(dict(sites=[s]), incorrect)


def test_dated_results_and_no_early_substitution():
    report = wine_calibration.report()
    assert [s["n"] for s in report["summary"]] == [67, 129, 124, 112]
    assert [s["predicted"] for s in report["summary"]] == [85, 167, 160, 148]
    assert all(s["n"] == 0 for year in ("2021", "2022", "2023") for s in report["annual"][year])
    assert [s["n"] for s in report["annual"]["2024"]] == [0, 65, 65, 62]
    assert report["summary"][2]["positives"] == 79
    for name, value in (("raw", 0.35840), ("calibrated", 0.26260), ("network", 0.25308)):
        assert report["summary"][2]["methods"][name]["brier"] == pytest.approx(value, abs=0.00001)
    _, rows = _gironde()
    for r in rows:
        assert bool(r["reason"]) == (r["calibrated"] is None)
        assert r["history_years"] == (
            []
            if r["as_of"] < "2024-06-01"
            else [2021, 2022]
            if r["year"] == 2024
            else [2021, 2022, 2023]
        )
