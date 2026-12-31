import json
import math

import pytest

from orbitrisk.timeseries.forecast_metrics import score


@pytest.mark.parametrize("target", ["yield_ha", "change_pct"])
def test_regression_errors_and_signed_bias(target: str) -> None:
    observed = (2, 4, 6, 8)
    predicted = (1, 4, 7, 5)
    metrics = score(target, observed, predicted)
    assert metrics == pytest.approx(
        dict(n=4, mae=1.25, rmse=math.sqrt(11 / 4), bias=-0.75, r2=0.45, median_ae=1)
    )
    json.dumps(metrics, allow_nan=False)


def test_negative_r2_is_not_clipped_and_perfect_predictions_score_one() -> None:
    actual = [-3.0, -1.0, 1.0]
    metrics = score("change_pct", actual, [1.0, 0.0, -3.0])
    assert metrics["r2"] == pytest.approx(1 - 33 / 8)
    assert metrics["median_ae"] == 4
    assert score("change_pct", actual, actual)["r2"] == 1


@pytest.mark.parametrize("actual", [[3.0], [0.1, 0.1, 0.1]])
def test_constant_target_has_undefined_r2_even_for_perfect_fit(actual: list[float]) -> None:
    assert score("yield_ha", actual, actual) == dict(
        n=len(actual), mae=0, rmse=0, bias=0, r2=None, median_ae=0
    )


def test_threshold_includes_one_half_and_auc_gives_half_credit_for_ties() -> None:
    actual = [0, 1, 1, 0, 1, 0]
    probabilities = [0, 0.5, 0.8, 0.5, 0.25, 0.7]
    metrics = score("drop_10", actual, probabilities)
    assert metrics == pytest.approx(
        dict(
            n=6,
            positives=3,
            brier=(0.25 + 0.04 + 0.25 + 0.5625 + 0.49) / 6,
            auc=(1.5 + 3 + 1) / 9,
            precision=0.5,
            recall=2 / 3,
            accuracy=0.5,
            tp=2,
            tn=1,
            fp=2,
            fn=1,
        )
    )
    assert metrics == score("drop_10", actual[::-1], probabilities[::-1])
    json.dumps(metrics, allow_nan=False)


def test_auc_extremes_and_undefined_denominators() -> None:
    assert score("drop_10", [1, 0], [1, 0])["auc"] == 1
    assert score("drop_10", [1, 0], [0, 1])["auc"] == 0
    tie = score("drop_10", [0, 1, 0, 0], [0.4] * 4)
    assert tie["auc"] == 0.5 and tie["precision"] is None and tie["recall"] == 0
    zero = score("drop_10", [0, 0], [0, 0])
    assert zero["accuracy"] == 1 and zero["brier"] == 0
    assert zero["auc"] is zero["precision"] is zero["recall"] is None
    one = score("drop_10", [1], [1])
    assert one["auc"] is None and one["precision"] == one["recall"] == 1


@pytest.mark.parametrize(
    "target,actual,predicted",
    [
        ("other", [1], [1]),
        ("drop_10", [], []),
        ("yield_ha", [1], [1, 2]),
        ("change_pct", [1, 2], [1]),
        ("change_pct", [math.nan], [1]),
        ("yield_ha", [1], [math.inf]),
        ("yield_ha", [[1]], [[2]]),
        ("drop_10", [1], [math.nan]),
        ("drop_10", [-math.inf], [0]),
        ("drop_10", [2], [0]),
        ("drop_10", [0.5], [0.5]),
        ("drop_10", [1], [-0.001]),
        ("drop_10", [0], [1.001]),
    ],
)
def test_invalid_target_or_inputs(target: str, actual: list[float], predicted: list[float]) -> None:
    with pytest.raises(ValueError):
        score(target, actual, predicted)
