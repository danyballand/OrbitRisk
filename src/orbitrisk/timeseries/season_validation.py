"""Compare forecast errors on matched harvests without refitting on the test data."""

from collections import defaultdict
from math import fsum
from statistics import fmean
from typing import Any

from orbitrisk.timeseries.preharvest import MONTHS, YEARS

Data = dict[str, Any]


def _sensitivity(gains: list[float], keys: list[str | int]) -> Data | None:
    """Smallest remaining gain when a whole campaign or region is removed."""
    groups: dict[str | int, list[float]] = defaultdict(list)
    for key, gain in zip(keys, gains, strict=True):
        groups[key].append(gain)
    if len(groups) < 2:
        return None
    total = fsum(gains)
    value, key = min(((total - fsum(v)) / (len(gains) - len(v)), k) for k, v in groups.items())
    return dict(gain=value, omitted=key)


def score(rows: list[Data], panel: str, methods: list[str]) -> Data:
    issued = [r for r in rows if r[panel]["predictions"] is not None]
    valid = [r for r in issued if r["actual"] is not None]
    metrics = {}
    years = [r["year"] for r in valid]
    regions = [r["region"] for r in valid]
    baseline = [abs(r[panel]["predictions"]["baseline"] - r["actual"]) for r in valid]
    for method in methods:
        if not valid:
            break
        errors = [r[panel]["predictions"][method] - r["actual"] for r in valid]
        gains = [b - abs(e) for b, e in zip(baseline, errors, strict=True)]
        metrics[method] = dict(
            mae=fmean(map(abs, errors)),
            bias=fmean(errors),
            gain=fmean(gains),
            wins=sum(g > 0 for g in gains),
            without_year=_sensitivity(gains, years),
            without_region=_sensitivity(gains, regions),
        )
    return dict(
        possible=len(rows),
        issued=len(issued),
        n=len(valid),
        years=len(set(years)),
        regions=len(set(regions)),
        metrics=metrics,
    )


def summary(rows: list[Data], panel: str, methods: list[str]) -> Data:
    periods = {m: [r for r in rows if r["month"] == m] for m in MONTHS}
    matched = set.intersection(
        *[
            {
                (r["code"], r["year"])
                for r in group
                if r[panel]["predictions"] is not None and r["actual"] is not None
            }
            for group in periods.values()
        ]
    )
    return {
        str(m): dict(
            all=score(group, panel, methods),
            paired=score([r for r in group if (r["code"], r["year"]) in matched], panel, methods),
            annual={
                str(y): score([r for r in group if r["year"] == y], panel, methods) for y in YEARS
            },
        )
        for m, group in periods.items()
    }
