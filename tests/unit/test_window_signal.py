import json
from datetime import date

import pytest

from orbitrisk.cli import main
from orbitrisk.timeseries.compositing import expected_periods
from orbitrisk.timeseries.triggers import detect_water_stress_trigger
from orbitrisk.timeseries.window import Sample, WindowSignal, window_signal


def july(*samples: Sample) -> WindowSignal:
    return window_signal(
        samples,
        start=date(2022, 7, 1),
        end=date(2022, 7, 30),
        anchor=date(2022, 7, 1),
        temporal="P10D",
        alpha=0.5,
        threshold=0.15,
        min_consecutive=2,
    )


def test_winter_breaks_legacy_false_continuity() -> None:
    dates = [date(2021, 8, 31), date(2022, 7, 1)]
    legacy = detect_water_stress_trigger([0.1, 0.1], threshold=0.15, min_consecutive=2, dates=dates)
    assert legacy.triggered
    result = window_signal(
        [Sample(day, 0.1) for day in dates],
        start=dates[0],
        end=dates[1],
        anchor=dates[0],
        temporal="P1M",
        alpha=0.35,
        threshold=0.15,
        min_consecutive=2,
    )
    assert result.critical_periods == []
    assert result.smoothed.count(None) == 10


@pytest.mark.parametrize(
    "middle",
    [
        [],
        [Sample(date(2022, 7, 11), 0.1, rejected=True)],
        [Sample(date(2022, 7, 11), None)],
        [Sample(date(2022, 7, 11), float("nan"))],
    ],
)
def test_gap_resets_signal_and_ema(middle: list[Sample]) -> None:
    result = july(Sample(date(2022, 7, 1), 0.0), *middle, Sample(date(2022, 7, 21), 0.1))
    assert result.smoothed == [0.0, None, 0.1]
    assert result.rejected_count == len(middle)
    assert not result.critical_periods


def test_historical_only_trigger_is_excluded() -> None:
    result = july(Sample(date(2020, 7, 1), 0), Sample(date(2020, 7, 11), 0))
    assert result.smoothed == [None] * 3
    assert not result.critical_periods


def test_adjacent_buckets_use_observation_dates_and_zero_ema() -> None:
    result = july(Sample(date(2022, 7, 19), 0.5), Sample(date(2022, 7, 1), -0.5))
    assert result.smoothed == [-0.5, 0.0, None]
    (period,) = result.critical_periods
    assert (period.start, period.end) == (date(2022, 7, 1), date(2022, 7, 19))


def test_duplicate_composites_are_not_consecutive() -> None:
    with pytest.raises(ValueError, match="single composite"):
        july(Sample(date(2022, 7, 1), 0), Sample(date(2022, 7, 5), 0))


def test_grid_keeps_original_anchor_and_clips_last_bucket() -> None:
    grid = expected_periods(
        start=date(2022, 7, 1),
        end=date(2022, 8, 31),
        anchor=date(2019, 6, 1),
        temporal="P10D",
    )
    assert len(grid) == 7
    assert grid[0] == (date(2022, 6, 25), date(2022, 7, 4))
    assert grid[-1] == (date(2022, 8, 24), date(2022, 8, 31))


def test_audit_archived_parcels(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["audit-time-2022"]) == 0
    rows = json.loads(capsys.readouterr().out)["parcels"]
    assert len(rows) == 10
    assert all(row["v1_trigger"] for row in rows)
    assert [r["aoi_id"] for r in rows if not r["v2_trigger"]] == ["FR_RPG23_BEZIERS_01"]
    for row in rows:
        for period in row["v2_periods"]:
            assert "2022-07-01" <= period["start"] <= period["end"] <= "2022-08-31"
