"""Season-specific NDMI analysis for the V2 engine."""

from datetime import date
from math import isfinite

from pydantic import BaseModel

from orbitrisk.schemas.request import DateRange, SeasonalRequest
from orbitrisk.schemas.response import CriticalPeriod, Observation, RiskResponse
from orbitrisk.timeseries.baseline import seasonal_baseline
from orbitrisk.timeseries.compositing import expected_periods
from orbitrisk.timeseries.window import Sample, WindowSignal, window_signal
from orbitrisk.validation.drought import DEFAULT_DROUGHT_VALIDATION_THRESHOLDS


def analyze_season(series: list[Observation], request: SeasonalRequest) -> WindowSignal:
    """Rebuild NDMI enrichment in place. Only earlier years supply baselines."""
    samples = []
    usable = []
    for obs in series:
        stats = obs.indices.get("ndmi")
        if stats is not None:
            # Archived composites can carry estimates from a different method.
            stats.ema = stats.anomaly_z = stats.baseline_percentile = None
            stats.baseline_count = None
        value = stats.mean if stats else None
        rejected = obs.quality == "rejected" or value is None or not isfinite(value)
        samples.append(Sample(obs.date, value, rejected))
        if not rejected:
            usable.append(obs)

    window = window_signal(
        samples,
        start=request.target.start,
        end=request.target.end,
        anchor=request.date_range.start,
        temporal=request.aggregation.temporal,
        alpha=request.time_series.smoothing.alpha,
        threshold=request.trigger.ndmi_ema_threshold,
        min_consecutive=request.trigger.min_consecutive_periods,
    )
    smoothed = dict(zip(window.period_starts, window.smoothed, strict=True))
    baseline = seasonal_baseline(
        [obs.date for obs in usable],
        [obs.indices["ndmi"].mean for obs in usable],
        max_years=request.time_series.baseline.years,
    )
    for i, obs in enumerate(usable):
        if obs.date < request.target.start:
            continue
        stats = obs.indices["ndmi"]
        stats.ema = smoothed[date.fromisoformat(obs.period.split("/")[0])]
        if i in baseline:
            point = baseline[i]
            stats.baseline_count = point.baseline_count
            stats.baseline_percentile = point.percentile
            stats.anomaly_z = point.z_score
    return window


class EpisodeEvidence(BaseModel):
    period: CriticalPeriod
    baseline_observations: int
    minimum_percentile: float | None
    low_percentile: bool | None


class SeasonalResult(BaseModel):
    target: DateRange
    expected_period_count: int
    missing_periods: list[str]
    unusable_periods: list[str]
    episodes: list[EpisodeEvidence]
    quote: RiskResponse


def seasonal_result(request: SeasonalRequest, quote: RiskResponse) -> SeasonalResult:
    grid = expected_periods(
        start=request.target.start,
        end=request.target.end,
        anchor=request.date_range.start,
        temporal=request.aggregation.temporal,
    )
    expected = [f"{start}/{end}" for start, end in grid]
    observed = {obs.period for obs in quote.series}
    usable = [o for o in quote.series if "ndmi" in o.indices and o.indices["ndmi"].ema is not None]
    usable_periods = {obs.period for obs in usable}
    episodes = []
    cutoff = DEFAULT_DROUGHT_VALIDATION_THRESHOLDS.max_clear_signal_percentile
    for period in quote.risk_signal.critical_periods:
        percentiles = [
            p
            for obs in usable
            if period.start <= obs.date <= period.end
            and (p := obs.indices["ndmi"].baseline_percentile) is not None
        ]
        minimum = min(percentiles, default=None)
        episodes.append(
            EpisodeEvidence(
                period=period,
                baseline_observations=len(percentiles),
                minimum_percentile=minimum,
                low_percentile=None if minimum is None else minimum <= cutoff,
            )
        )
    return SeasonalResult(
        target=request.target,
        expected_period_count=len(grid),
        missing_periods=[p for p in expected if p not in observed],
        unusable_periods=[o.period for o in quote.series if o.period not in usable_periods],
        episodes=episodes,
        quote=quote,
    )
