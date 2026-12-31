import json
import math
from typing import Any

import pytest

from orbitrisk.timeseries.backtest_metrics import summarize
from orbitrisk.timeseries.forecast_metrics import score


def observation(
    year: int, code: str, actual: float, baseline: float, linear: float, forest: float
) -> dict[str, Any]:
    return dict(
        id=f"{year}-{code}",
        year=year,
        department=code,
        actual=actual,
        predictions=dict(baseline=baseline, linear=linear, forest=forest),
    )


@pytest.mark.parametrize("target", ["yield_ha", "change_pct"])
def test_pooled_mae_and_unweighted_annual_gains_are_distinct(target: str) -> None:
    rows = [
        observation(2024, "01", 20, 19, 17, 20),
        observation(2019, "01", 10, 14, 11, 18),
        observation(2021, "2B", 15, 17, 13, 15),
        observation(2019, "2B", 10, 6, 9, 2),
    ]
    result = summarize(target, rows)
    assert result == summarize(target, rows[::-1])
    assert result["years"] == [2019, 2021, 2024] and result["n"] == 4
    assert list(result["annual"]) == ["2019", "2021", "2024"]
    assert result["calibration"] == {}
    assert set(result["scores"]) == {"baseline", "linear", "forest"}
    assert result["annual"]["2019"]["linear"] == score(target, [10, 10], [11, 9])
    assert result["scores"]["baseline"]["mae"] == 11 / 4
    assert result["scores"]["linear"]["mae"] == 7 / 4
    assert set(result["comparisons"]) == {"linear", "forest"}
    assert result["comparisons"]["linear"] == pytest.approx(
        dict(
            improvement_pct=100 * (1 - 7 / 11),
            years_better=1,
            years_equal=1,
            years_worse=1,
            yearly_mean_gain=(3 + 0 - 2) / 3,
            yearly_gain_min=-2,
            yearly_gain_max=3,
        )
    )
    forest = result["comparisons"]["forest"]
    assert forest["improvement_pct"] == pytest.approx(100 * (1 - 16 / 11))
    assert forest["years_better"] == 2 and forest["yearly_mean_gain"] == pytest.approx(-1 / 3)


def test_brier_skill_and_reliability_at_every_bin_edge_including_one() -> None:
    actual = [0, 1, 1, 0, 1, 0]
    probabilities = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    rows = [
        observation(2020 + i // 3, f"{i + 1:02}", y, 0.5, probabilities[i], y)
        for i, y in enumerate(actual)
    ]
    result = summarize("drop_10", rows)
    json.dumps(result, allow_nan=False)
    assert result["scores"]["linear"] == score("drop_10", actual, probabilities)
    assert result["comparisons"]["linear"]["improvement_pct"] == pytest.approx(-60)
    assert result["comparisons"]["forest"]["improvement_pct"] == 100
    assert result["comparisons"]["forest"]["yearly_mean_gain"] == 0.25
    reliability = result["calibration"]
    assert set(reliability) == {"baseline", "linear", "forest"}
    for bins in reliability.values():
        assert len(bins) == 5
        assert sum(b["n"] for b in bins) == 6
        assert sum(b["positives"] for b in bins) == 3
    for i, item in enumerate(reliability["linear"]):
        assert item["lower"] == i / 5 and item["upper"] == (i + 1) / 5
        assert item["n"] == (1 if i < 4 else 2)
        assert item["mean_prediction"] == (probabilities[i] if i < 4 else 0.9)
        assert item["observed_rate"] == (actual[i] if i < 4 else 0.5)
    assert reliability["baseline"][0] == dict(
        lower=0, upper=0.2, n=0, positives=0, observed_rate=None, mean_prediction=None
    )
    assert reliability["baseline"][2]["n"] == 6


@pytest.mark.parametrize("target", ["yield_ha", "change_pct", "drop_10"])
def test_zero_reference_loss_keeps_absolute_gains_only(target: str) -> None:
    result = summarize(target, [observation(2025, "33", 1, 1, 1, 0)])
    for method in ("linear", "forest"):
        assert result["comparisons"][method]["improvement_pct"] is None
    assert result["comparisons"]["forest"]["yearly_mean_gain"] == -1
    assert result["comparisons"]["linear"]["years_equal"] == 1
    assert result["scores"] == result["annual"]["2025"]


def test_refuse_empty_duplicate_and_incomplete_cohorts() -> None:
    row = observation(2025, "33", 1, 0.3, 0.5, 0.8)
    with pytest.raises(ValueError):
        summarize("drop_10", [])
    with pytest.raises(ValueError, match="Doublon"):
        summarize("drop_10", [row, row | {"id": "different"}])
    for invalid in (
        row | {"year": "2025"},
        row | {"department": None},
        row | {"actual": math.nan},
        row | {"predictions": None},
        row | {"predictions": {"forest": 0.5}},
        row | {"predictions": dict(row["predictions"], linear=1.1)},
    ):
        with pytest.raises(ValueError):
            summarize("drop_10", [invalid])
