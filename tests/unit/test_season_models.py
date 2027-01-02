"""Common eligibility, additional satellite measurement and reproducible yield estimates."""

import json
from datetime import date

import numpy as np
import pytest

from orbitrisk.timeseries import preharvest
from orbitrisk.timeseries import season_models as model

CUTOFF = date(2025, 7, 1)
SOIL = ["soil_mm", "soil_anomaly_mm"]
ALL = [*SOIL, "moisture"]


def _sample(i):
    x = dict.fromkeys(model.ANOMALY, 0)
    x.update(
        temp_anomaly_c=i % 5 - 2,
        rain_anomaly_mm=i % 7 - 3,
        dry_days=i % 3,
        soil_mm=100 + i % 4,
        soil_anomaly_mm=i % 4 - 1.5,
        moisture=0.1 + (i % 2) * 0.2,
    )
    return dict(
        year=2022 + i // 10,
        code=f"{i % 10 + 1:02d}",
        region="44",
        station="07190",
        available="2024-06-01",
        base=40.0,
        delta=100 * x["moisture"] - 20,
        x=x,
    )


@pytest.fixture
def fold():
    train = [_sample(i) for i in range(20)]
    test = _sample(0)
    del test["delta"]
    test.update(year=2025, code="33", region="75", station="07510", available="2025-06-30")
    return train, [test]


def _issue(train, tests, extra=ALL):
    return model.issue(train, tests, CUTOFF, "75", {"07510", "07520"}, extra)


@pytest.mark.parametrize(
    ("extra", "stages"),
    [([], []), (SOIL, ["soil"]), (["moisture"], ["satellite"]), (ALL, ["soil", "satellite"])],
)
def test_models_share_one_fold_and_base_weather_is_unchanged(fold, extra, stages):
    train, tests = fold
    predictions, audit = _issue(train, tests, extra)
    original, _ = preharvest.issue(train, tests, CUTOFF, "75", {"07510", "07520"}, "station")
    methods = ["baseline", "water", "anomaly", *stages, "nonlinear"]
    assert model.methods(extra) == list(predictions["33"]) == list(audit["models"]) == methods
    assert predictions["33"]["baseline"] == 40
    assert predictions["33"]["water"] == pytest.approx(
        original["33"]["predictions"]["water"]["value"], abs=1e-12
    )
    assert audit["penalty"] == 10.0
    assert (audit["n"], audit["years"], audit["latest"]) == (20, [2022, 2023], "2024-06-01")
    assert audit["columns"] == [*model.ANOMALY, *extra]
    assert all(v >= 0 for v in predictions["33"].values())
    json.dumps([predictions, audit], allow_nan=False)


def test_satellite_only_affects_its_own_stage_and_nonlinear_model(fold):
    train, tests = fold
    test = tests[0]
    other = test | dict(code="40", x=test["x"] | dict(moisture=0.3))
    pred, audit = _issue(train, [test, other], ["moisture", *SOIL])
    for method in ("baseline", "water", "anomaly", "soil"):
        assert pred["33"][method] == pred["40"][method]
    for method in ("satellite", "nonlinear"):
        assert pred["33"][method] < pred["40"][method]
    # No test row, even an extreme one, can change the fit.
    other["x"]["rain_anomaly_mm"] = 700
    changed, second = _issue(train, [test, other])
    assert second == audit
    assert changed["33"] == pytest.approx(pred["33"])


def test_interaction_learns_a_pattern_invisible_to_linear_methods(fold):
    train, tests = fold
    for i, row in enumerate(train):
        x = dict.fromkeys(model.ANOMALY, 0)
        x.update(temp_anomaly_c=(-1) ** (i % 2), rain_anomaly_mm=(-1) ** (i // 2))
        row.update(x=x, delta=15 * x["temp_anomaly_c"] * x["rain_anomaly_mm"])
    tests[0]["x"] = train[0]["x"]
    pred, audit = _issue(train, tests, [])
    assert pred["33"]["anomaly"] == pytest.approx(40)
    assert pred["33"]["nonlinear"] == pytest.approx(44)
    assert audit["models"]["nonlinear"]["coef"][-1] == pytest.approx(10)


def test_audit_replays_the_nonlinear_prediction_with_clipping(fold):
    train, tests = fold
    tests[0]["x"]["rain_anomaly_mm"] = 500
    predictions, audit = _issue(train, tests)
    fit = audit["models"]["nonlinear"]
    x = np.array([tests[0]["x"][k] for k in audit["columns"]])
    clipped = np.clip(x, fit["minimum"], fit["maximum"])
    centered = clipped - fit["knots"]
    t, r = [audit["columns"].index(k) for k in fit["interaction"]]
    basis = np.r_[clipped, abs(centered), centered[t] * centered[r]]
    change = fit["intercept"] + (basis - fit["center"]) / fit["scale"] @ fit["coef"]
    assert predictions["33"]["nonlinear"] == pytest.approx(max(0, 40 * (1 + change / 100)))


def test_nonnegative_yield_and_no_nonlinear_extrapolation(fold):
    train, tests = fold
    for i, row in enumerate(train):
        row.update(x=dict.fromkeys(model.ANOMALY, 0) | {"dry_days": i % 2}, delta=-50 * (i % 2))
    tests[0]["x"]["dry_days"] = 10
    result, _ = _issue(train, tests, [])
    tests[0]["x"]["dry_days"] = 1
    edge, _ = _issue(train, tests, [])
    assert result["33"]["water"] == 0
    assert result["33"]["nonlinear"] == edge["33"]["nonlinear"] > 0


@pytest.mark.parametrize(
    ("partition", "change"),
    [
        (0, {"year": 2024}),
        (0, {"station": "07520"}),
        (0, {"region": "75"}),
        (0, {"delta": np.nan}),
        (0, {"delta": -101}),
        (0, {"available": "2025-07-01"}),
        (1, {"year": 2023}),
        (1, {"region": "44"}),
        (1, {"actual": None}),
        (1, {"delta": 1}),
        (1, {"base": 0}),
        (1, {"available": "2025-07-01"}),
        (1, {"available": None}),
    ],
)
def test_invalid_or_leaking_fold_is_rejected(fold, partition, change):
    fold[partition][0].update(change)
    with pytest.raises(ValueError):
        _issue(*fold)


def test_omitted_held_station_cannot_reenter_training(fold):
    train, tests = fold
    train[0]["station"] = tests[0]["station"]
    with pytest.raises(ValueError):
        model.issue(train, tests, CUTOFF, "75", set(), ALL)


def test_duplicate_and_invalid_indicators_are_rejected(fold):
    train, tests = fold
    with pytest.raises(ValueError):
        _issue(train + [train[0]], tests)
    for extra in (["delta"], ["dry_days"], ["moisture", "moisture"]):
        with pytest.raises(ValueError):
            _issue(train, tests, extra)
    for invalid in [np.nan, None, np.inf, "0.12", False]:
        train[0]["x"]["moisture"] = invalid
        with pytest.raises(ValueError):
            _issue(train, tests)
    del train[0]["x"]["moisture"]
    with pytest.raises(ValueError):
        _issue(train, tests)
    assert _issue(train, tests, SOIL)[0]


def test_short_folds_abstain_together(fold):
    train, tests = fold
    for rows in ([], train[6:15], train[:10]):
        out, audit = _issue(rows, tests)
        assert not out and not audit["models"] and audit["n"] == len(rows)
    assert _issue(train, [])[0] == {}
    assert _issue(train[5:15], tests)[0]
