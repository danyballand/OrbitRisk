"""Recompute a signal within one season, independently of historical smoothing."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from math import isfinite

from orbitrisk.schemas.response import CriticalPeriod
from orbitrisk.timeseries.compositing import expected_periods
from orbitrisk.timeseries.smoothing import ema
from orbitrisk.timeseries.triggers import detect_water_stress_trigger


@dataclass(frozen=True)
class Sample:
    observed: date
    value: float | None
    rejected: bool = False


@dataclass(frozen=True)
class WindowSignal:
    period_starts: list[date]
    smoothed: list[float | None]
    rejected_count: int
    critical_periods: list[CriticalPeriod]


def window_signal(
    samples: Iterable[Sample],
    *,
    start: date,
    end: date,
    anchor: date,
    temporal: str,
    alpha: float,
    threshold: float,
    min_consecutive: int,
) -> WindowSignal:
    """Consume one selected observation per bucket. Gaps reset EMA and run length."""
    if min_consecutive < 1 or not 0 < alpha <= 1 or not isfinite(threshold):
        raise ValueError("Invalid signal parameters")
    grid = expected_periods(start=start, end=end, anchor=anchor, temporal=temporal)
    selected = iter(
        sorted((s for s in samples if start <= s.observed <= end), key=lambda s: s.observed)
    )
    sample = next(selected, None)
    smoothed: list[float | None] = [None] * len(grid)
    critical: list[CriticalPeriod] = []
    rejected = 0
    values: list[float] = []
    dates: list[date] = []

    def finish_segment(stop: int) -> None:
        if not values:
            return
        segment = ema(values, alpha=alpha)
        smoothed[stop - len(segment) : stop] = segment
        trigger = detect_water_stress_trigger(
            segment, threshold=threshold, min_consecutive=min_consecutive, dates=dates
        )
        critical.extend(trigger.periods)
        dates.clear()
        values.clear()

    for i, (_, last) in enumerate(grid):
        if sample is None or sample.observed > last:
            finish_segment(i)
            continue
        if sample.rejected or sample.value is None or not isfinite(sample.value):
            rejected += 1
            finish_segment(i)
        else:
            dates.append(sample.observed)
            values.append(sample.value)
        sample = next(selected, None)
        if sample is not None and sample.observed <= last:
            raise ValueError("Expected a single composite per period")
    finish_segment(len(grid))
    return WindowSignal([first for first, _ in grid], smoothed, rejected, critical)
