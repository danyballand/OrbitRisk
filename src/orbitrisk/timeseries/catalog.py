"""Calendar-aware descriptive series. Missing points never become zeros."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from statistics import fmean, linear_regression
from typing import Any


def summarize(series: list[tuple[date, float | None, int]], cadence: str) -> dict[str, Any]:
    groups: dict[int, list[float]] = defaultdict(list)
    for day, value, _ in series:
        if value is not None:
            groups[day.month if cadence == "month" else 0].append(value)
    points = []
    for day, value, count in series:
        peers = groups[day.month if cadence == "month" else 0]
        delta = value - fmean(peers) if value is not None and len(peers) >= 3 else None
        points.append(dict(date=day, value=value, count=count, anomaly=delta))
    valid = [(day.year, v) for day, v, _ in series if v is not None]
    slope = None
    if cadence == "year" and len(valid) >= 3:
        slope = linear_regression([x for x, _ in valid], [v for _, v in valid]).slope
    return dict(cadence=cadence, points=points, slope=slope, missing=len(series) - len(valid))


def observations(
    start: date, end: date, values: dict[date, float], field: str | None
) -> list[dict[str, Any]]:
    if (end - start).days > 36600:
        raise ValueError("Select at most 100 years")
    if field not in ("RR", "TM"):
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        return [summarize([(d, values.get(d), int(d in values)) for d in days], "day")]
    annual: list[tuple[date, float | None, int]] = []
    monthly = []
    for year in range(start.year, end.year + 1):
        dates = [date(year, m, 1) for m in range(1, 13)]
        available = []
        for d in dates:
            if start <= d <= end:
                monthly.append((d, values.get(d), int(d in values)))
                if d in values:
                    available.append(values[d])
        total = None
        if len(available) == 12:
            weights = [monthrange(year, m)[1] for m in range(1, 13)]
            total = sum(available) if field == "RR" else fmean(available, weights)
        annual.append((dates[0], total, len(available)))
    return [summarize(annual, "year"), summarize(monthly, "month")]
