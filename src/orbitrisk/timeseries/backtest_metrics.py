"""Compare out-of-sample predictions for one forecast date on matched department-years."""

import math
from bisect import bisect_right
from collections import defaultdict
from typing import Any

from orbitrisk.timeseries.forecast import METHODS
from orbitrisk.timeseries.forecast_metrics import score

Data = dict[str, Any]
EDGES = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)


def _scores(target: str, rows: list[Data]) -> Data:
    actual = [r["actual"] for r in rows]
    return {
        method: score(target, actual, [r["predictions"][method] for r in rows])
        for method in METHODS
    }


def _comparison(method: str, loss: str, pooled: Data, annual: Data) -> Data:
    baseline = pooled["baseline"][loss]
    relative = 100 * (1 - pooled[method][loss] / baseline) if baseline else None
    gains = [group["baseline"][loss] - group[method][loss] for group in annual.values()]
    return dict(
        improvement_pct=relative,
        years_better=sum(g > 0 for g in gains),
        years_equal=sum(g == 0 for g in gains),
        years_worse=sum(g < 0 for g in gains),
        yearly_mean_gain=math.fsum(gains) / len(gains),
        yearly_gain_min=min(gains),
        yearly_gain_max=max(gains),
    )


def _calibration(method: str, rows: list[Data]) -> list[Data]:
    """Reliability bins only. Never adjust the probabilities on the evaluation set."""
    bins: list[list[float]] = [[] for _ in range(5)]
    positives = [0] * len(bins)
    for row in rows:
        p = float(row["predictions"][method])
        # Internal edges start the next interval. The last interval includes 1.
        index = bisect_right(EDGES[1:-1], p)
        bins[index].append(p)
        positives[index] += int(row["actual"])
    return [
        dict(
            lower=EDGES[i],
            upper=EDGES[i + 1],
            n=len(values),
            positives=positives[i],
            mean_prediction=math.fsum(values) / len(values) if values else None,
            observed_rate=positives[i] / len(values) if values else None,
        )
        for i, values in enumerate(bins)
    ]


def summarize(target: str, rows: list[Data]) -> Data:
    """Pool observations for relative skill and weight each year equally for absolute gains."""
    if not rows:
        raise ValueError("Aucune observation appariée à évaluer.")
    grouped: dict[int, list[Data]] = defaultdict(list)
    seen: set[tuple[str, int]] = set()
    for row in rows:
        code, year = row.get("department"), row.get("year")
        forecasts = row.get("predictions")
        if not isinstance(code, str) or not code or type(year) is not int:
            raise ValueError("Département ou année invalide.")
        if (code, year) in seen:
            raise ValueError(f"Doublon département-année pour {code} en {year}.")
        if (
            "actual" not in row
            or not isinstance(forecasts, dict)
            or not all(method in forecasts for method in METHODS)
        ):
            raise ValueError("Observation ou prévisions manquantes.")
        seen.add((code, year))
        grouped[year].append(row)

    years = sorted(grouped)
    pooled = _scores(target, rows)
    annual = {str(year): _scores(target, grouped[year]) for year in years}
    binary = target == "drop_10"
    loss = "brier" if binary else "mae"
    return dict(
        n=len(rows),
        years=years,
        scores=pooled,
        annual=annual,
        comparisons={
            method: _comparison(method, loss, pooled, annual)
            for method in METHODS
            if method != "baseline"
        },
        calibration={method: _calibration(method, rows) for method in METHODS} if binary else {},
    )
