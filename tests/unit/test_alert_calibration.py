"""Chronological selection, reusable sigmoid and budgeted yield-loss alerts."""

import json
import math

import pytest

from orbitrisk.timeseries import alert_calibration as calibration
from orbitrisk.timeseries.alert_calibration import apply, calibrate, stats


@pytest.fixture
def rows():
    return [
        dict(
            department=f"{i + 1:02d}",
            year=year,
            month=6,
            actual=int(i < 4),
            balanced=0.8 + i / 100 if i < 4 else 0.1 + i / 100,
            available_on=f"{year + 1}-04-15",
            undated=False,
        )
        for year in (2018, 2019, 2020)
        for i in range(10)
    ]


def test_chronological_cutoff_including_partial_and_missing_notices(rows):
    pytest.importorskip("sklearn")
    rows[0].update(available_on="2022-06-01", undated=True)
    rows[1].update(available_on=None, undated=True)
    rows[2].update(available_on="2022-06-01")
    reference = calibrate(rows, 2022, 6)
    extra = [
        rows[0] | dict(month=7),
        rows[0] | dict(year=2021),
        rows[0] | dict(year=2022),
        rows[0] | dict(year=2023),
        rows[0] | dict(department="13", available_on="2022-06-02"),
    ]
    supplied = (rows + extra)[::-1]
    before = json.dumps(supplied)
    result = calibrate(supplied, 2022, 6)
    assert json.dumps(supplied) == before
    assert result["years"] == [2018, 2019, 2020]
    assert result["cutoff"] == "2022-06-01"
    assert result["n"] == 30 and result["undated"] == 2
    assert result["positives"] == 12 and result["negatives"] == 18
    assert result == reference | {"excluded": dict(horizon=1, lag=3, late=1)}
    for row in extra:
        row.update(actual=0, balanced=0.03)
    assert result == calibrate(supplied, 2022, 6)


def test_portable_sigmoid_matches_unweighted_logistic_on_clipped_logits(rows):
    pytest.importorskip("sklearn")
    from sklearn.linear_model import LogisticRegression

    rows[0]["balanced"], rows[-1]["balanced"] = 1, 0
    model = json.loads(json.dumps(calibrate(rows, 2022, 6), allow_nan=False))
    assert model["status"] == "ok" and model["reason"] is None
    assert model["epsilon"] == 1e-6

    def feature(score):
        p = min(1 - 1e-6, max(1e-6, score))
        return [math.log(p / (1 - p))]

    reference = LogisticRegression(C=1.0, class_weight=None, max_iter=1000).fit(
        [feature(r["balanced"]) for r in rows], [r["actual"] for r in rows]
    )
    scores = [0, 1e-7, 0.2, 0.5, 0.84, 0.999999, 1]
    expected = reference.predict_proba([feature(p) for p in scores])[:, 1]
    assert [apply(model, p) for p in scores] == pytest.approx(expected, abs=1e-12)
    cases = [r | dict(p=apply(model, r["balanced"])) for r in rows]
    threshold = model["threshold"]
    assert model["historical"] == stats(cases, "p", threshold)
    assert model["historical"]["f2"] == 1
    assert threshold == math.floor(100 * min(r["p"] for r in cases if r["actual"])) / 100


def test_requires_three_seasons_and_ten_examples_of_each_class(rows):
    two_years = [dict(r, actual=i % 2) for i, r in enumerate(rows[:20])]
    for sample in (
        [],
        two_years,
        [dict(r, actual=int(i < 9)) for i, r in enumerate(rows)],
        [dict(r, actual=int(i >= 9)) for i, r in enumerate(rows)],
    ):
        result = calibrate(sample, 2022, 6)
        assert result["status"] == "insufficient" and result["reason"]
        assert result["coefficient"] is result["intercept"] is None
        assert result["threshold"] is result["historical"] is None
        with pytest.raises(ValueError, match="insuffisant"):
            apply(result, 0.5)


def test_exact_minimum_is_sufficient(rows):
    pytest.importorskip("sklearn")
    rows = [r for i, r in enumerate(rows) if i < 10 or i % 2 == 0]
    for i, row in enumerate(rows):
        row.update(actual=i % 2, balanced=0.9 if i % 2 else 0.1)
    result = calibrate(rows, 2022, 6)
    assert result["positives"] == result["negatives"] == 10
    assert result["status"] == "ok"


@pytest.mark.parametrize("constant", [False, True])
def test_nonpositive_slope_cannot_reverse_risk_order(rows, constant):
    pytest.importorskip("sklearn")
    for row in rows:
        row["balanced"] = 0.9 if constant else 1 - row["balanced"]
    result = calibrate(rows, 2022, 6)
    assert result["status"] == "abstain" and "Pente" in result["reason"]
    assert result["threshold"] is result["historical"] is None
    assert result["coefficient"] == 0
    assert result["intercept"] == pytest.approx(math.log(12 / 18))
    assert [apply(result, p) for p in (0, 0.5, 1)] == pytest.approx([0.4] * 3)


def test_no_admissible_positive_threshold_keeps_fitted_probabilities(rows):
    pytest.importorskip("sklearn")
    # All losses are tied with six non-losses, exceeding the permitted 3/18.
    for i, row in enumerate(rows):
        row["balanced"] = 0.9 if i % 10 < 6 else 0.1
    result = calibrate(rows, 2022, 6)
    assert result["status"] == "abstain" and "20 %" in result["reason"]
    assert result["threshold"] is result["historical"] is None
    assert result["coefficient"] > 0
    assert apply(result, 0.9) > apply(result, 0.1)


def test_threshold_budget_ties_and_grid():
    def cases(tp, fp, probability):
        return [dict(actual=int(i < tp), calibrated=probability) for i in range(tp + fp)]

    # Tied F2 of 40/48 and 45/54. Prefer no FP, then the highest grid threshold.
    points = cases(8, 0, 0.879) + cases(1, 5, 0.4) + cases(1, 20, 0.1)
    assert calibration._threshold(points) == 0.87
    points[0]["calibrated"] = 0.4
    assert calibration._threshold(points) == 0.4  # Exactly 20% FPR.
    points[-1]["calibrated"] = 0.4
    assert calibration._threshold(points) == 0.87
    assert calibration._threshold(cases(10, 0, 1) + cases(0, 10, 0)) == 0.99
    assert calibration._threshold(cases(10, 0, 0.01) + cases(0, 10, 0)) == 0.01
    assert calibration._threshold(cases(10, 0, 0.009) + cases(0, 10, 0)) is None


def test_stats_fixed_or_per_row_threshold_and_undefined_rates():
    points = [
        dict(actual=1, score=0.5, limit=0.5),
        dict(actual=0, score=0.6, limit=0.7),
        dict(actual=1, score=0.1, limit=0.2),
        dict(actual=0, score=0.3, limit=0.3),
        dict(actual=0, score=0.2, limit=0.4),
    ]
    result = stats(points, "score", "limit")
    assert result == pytest.approx(
        dict(
            n=5,
            positives=2,
            tp=1,
            tn=2,
            fp=1,
            fn=1,
            recall=0.5,
            precision=0.5,
            fpr=1 / 3,
            f2=0.5,
            brier=(0.25 + 0.36 + 0.81 + 0.09 + 0.04) / 5,
        )
    )
    fixed = stats(points, "score", 0.6)
    assert fixed["tp"] == 0 and fixed["fp"] == 1 and fixed["f2"] == 0
    assert fixed["brier"] == result["brier"]
    assert stats(points[:1], "score", 0.5)["fpr"] is None
    none = stats(points[1:2], "score", 1.0)
    assert none["f2"] is none["recall"] is none["precision"] is None
    assert stats(points[1:2], "score", 0.1)["f2"] == 0
    empty = stats([], "score", "limit")
    assert empty["n"] == empty["positives"] == empty["tp"] == empty["tn"] == 0
    assert empty["brier"] is empty["fpr"] is empty["f2"] is None


@pytest.mark.parametrize(
    "change",
    [
        dict(actual=2),
        dict(actual=True),
        dict(department="20"),
        dict(year=2020.5),
        dict(month=13),
        dict(undated=1),
        dict(available_on="2021-02-29"),
        dict(available_on="20200101"),
        dict(balanced=-0.1),
        dict(balanced=float("nan")),
    ],
)
def test_invalid_history_even_outside_cutoff(rows, change):
    with pytest.raises(ValueError):
        calibrate([rows[0] | change], 2017, 6)


def test_reject_duplicate_even_outside_cutoff(rows):
    with pytest.raises(ValueError, match="Doublon"):
        calibrate(rows + [rows[0] | dict(actual=0)], 2017, 6)


def test_invalid_score_threshold_and_date(rows):
    with pytest.raises(ValueError):
        calibrate(rows, 2022, 0)
    for p in (float("inf"), 1.1, True, None):
        with pytest.raises(ValueError):
            stats(rows, "balanced", p)
        with pytest.raises(ValueError):
            apply(dict(coefficient=1, intercept=0, epsilon=1e-6), p)
    with pytest.raises(ValueError):
        stats(rows, "balanced", "unknown")
    with pytest.raises(ValueError):
        stats(rows, "unknown", 0.5)
