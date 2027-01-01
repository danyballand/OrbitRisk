"""Chronological calibration, isolation and reproducibility of paired crop models."""

import json
from copy import deepcopy
from math import exp, fsum, log

import pytest

from orbitrisk.timeseries import crop_models as models
from orbitrisk.timeseries import phenology_models

pytest.importorskip("sklearn")


def sample(seasons=8):
    years = [2014 + i for i in range(seasons) for _ in range(12)]
    x = [[float(i % 12), float((i * 13) % 7), 1.0] for i in range(len(years))]
    y = [int(i % 12 >= 7 or i % 9 == 0) for i in range(len(years))]
    return x, y, years, [[1.0, 0.0, 1.0], [9.0, 4.0, 1.0]]


def reference(x, y, test):
    keys = [str(i) for i in range(len(x[0]))]
    train = [dict(x=dict(zip(keys, row, strict=True)), y=v) for row, v in zip(x, y, strict=True)]
    held = [dict(x=dict(zip(keys, row, strict=True))) for row in test]
    return phenology_models._predict(keys, train, held)[0]


def test_logistic_matches_phase_46_exactly_and_models_are_repeatable():
    args = sample()
    original = deepcopy(args)
    x, y, years, test = args
    predictions, audit = models.fit_predict(*args)
    assert args == original
    assert (predictions, audit) == models.fit_predict(*args)
    assert all(list(row) == list(models.METHODS) for row in predictions)
    assert all(0 <= p <= 1 for row in predictions for p in row.values())
    assert all(row["frequency"] == sum(y) / len(y) for row in predictions)
    assert [r["logistic"] for r in predictions] == reference(x, y, test)
    assert models.logistic(x, y, test) == reference(x, y, test)
    for name in ("trees", "boosting"):
        assert predictions[0][name] < predictions[1][name]
    assert predictions[0]["trees"] != predictions[0]["boosting"]
    json.dumps([predictions, audit], allow_nan=False)


def test_test_rows_cannot_fit_scaler_calibration_or_trees():
    x, y, years, test = sample()
    before, first = models.fit_predict(x, y, years, test)
    after, second = models.fit_predict(x, y, years, [test[1], [1e9, -1e9, 0.0], test[0]])
    assert first == second
    assert before[0] == pytest.approx(after[2])
    assert before[1] == pytest.approx(after[0])


def test_inner_training_ends_two_calendar_years_before_every_validation():
    x, y, years, test = sample()
    # Missing campaign and unsorted rows detect index-based or contiguous splits.
    years = [yr + int(yr > 2015) for yr in years]
    rows, audit = models.fit_predict(x[::-1], y[::-1], years[::-1], test)
    assert audit["calibrated"] and audit["calibration_reason"] is None
    assert audit["calibration_n"] == 72
    assert [f["year"] for f in audit["calibration_folds"]] == list(range(2017, 2023))
    b, w = audit["offset"], audit["weight"]
    assert 0 <= w <= 1
    errors, gradients = [], []
    for fold in audit["calibration_folds"]:
        year = fold["year"]
        past = [i for i, t in enumerate(years) if t <= year - 2]
        current = [i for i, t in enumerate(years) if t == year]
        assert fold["train_years"] == sorted({years[i] for i in past})
        assert fold["train_n"] == len(past)
        f = sum(y[i] for i in past) / len(past)
        assert fold["frequency"] == f
        p = reference([x[i] for i in past], [y[i] for i in past], [x[i] for i in current])
        assert fold["mean_logistic"] == pytest.approx(fsum(p) / len(p))
        base = log(f / (1 - f))
        for i, raw in zip(current, p, strict=True):
            delta = log(raw / (1 - raw)) - base
            error = 1 / (1 + exp(-base - b - w * delta)) - y[i]
            errors.append(error)
            gradients.append(error * delta)
    assert fsum(errors) + b * audit["penalty"] == pytest.approx(0, abs=1e-8)
    derivative = fsum(gradients) + w * audit["penalty"]
    if w == 0:
        assert derivative >= -1e-8
    elif w == 1:
        assert derivative <= 1e-8
    else:
        assert derivative == pytest.approx(0, abs=1e-8)
    for row in rows:
        f, raw = row["frequency"], row["logistic"]
        z = b + (1 - w) * log(f / (1 - f)) + w * log(raw / (1 - raw))
        assert row["calibrated"] == pytest.approx(1 / (1 + exp(-z)))


def test_future_and_validation_labels_cannot_change_earlier_predictions():
    x, y, years, test = sample()
    _, before = models.fit_predict(x, y, years, test)
    altered = [value if t <= 2015 else 0 for value, t in zip(y, years, strict=True)]
    _, after = models.fit_predict(x, altered, years, test)
    a, b = [v["calibration_folds"][0] for v in (before, after)]
    assert a["year"] == b["year"] == 2017
    assert a["frequency"] == b["frequency"]
    assert a["mean_logistic"] == b["mean_logistic"]
    assert a["positives"] != b["positives"]


@pytest.mark.parametrize(("seasons", "count"), [(2, 0), (4, 12), (5, 24), (8, 60)])
def test_small_or_one_class_validation_falls_back_to_frequency(seasons, count):
    x, y, years, test = sample(seasons)
    if seasons == 8:
        y = [v if t < 2017 else 0 for v, t in zip(y, years, strict=True)]
    rows, audit = models.fit_predict(x, y, years, test)
    assert audit["calibration_n"] == count
    assert not audit["calibrated"] and audit["calibration_reason"]
    assert audit["weight"] is None and audit["offset"] is None
    assert all(r["calibrated"] == r["frequency"] for r in rows)


def test_one_large_validation_campaign_does_not_replace_two_campaigns():
    x, y, years, test = sample(4)
    rows, audit = models.fit_predict(x * 3, y * 3, years * 3, test)
    assert audit["calibration_n"] == 36
    assert len(audit["calibration_folds"]) == 1
    assert not audit["calibrated"]
    assert all(r["calibrated"] == r["frequency"] for r in rows)


def test_calibration_suppresses_an_inverted_signal_instead_of_reversing_it():
    x, y, years, test = sample(5)
    y = [int((v[0] > 5) == (t < 2017)) for v, t in zip(x, years, strict=True)]
    rows, audit = models.fit_predict(x * 2, y * 2, years * 2, test)
    assert audit["calibrated"] and audit["weight"] == 0
    assert rows[0]["calibrated"] == rows[1]["calibrated"]
    assert rows[0]["logistic"] != rows[1]["logistic"]


def test_malformed_or_insufficient_folds_fail_before_training():
    x, y, years, test = sample()
    for args in (
        (x[:-1], y, years, test),
        (x, y, years[:-1], test),
        (x, y, years, []),
        (x, y, years, [[1.0]]),
        (x, y, years, [[1.0, 1.0, float("inf")]]),
        ([[float("nan"), 0.0, 1.0]] + x[1:], y, years, test),
        (x, y, [2020] * len(y), test),
        (x, [0] * len(y), years, test),
        (x, [2] + y[1:], years, test),
        (x[:6], y[:6], [2020, 2021] * 3, test),
    ):
        with pytest.raises(ValueError):
            models.fit_predict(*args)
