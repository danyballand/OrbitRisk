"""Rescore paired July forecasts in whole harvest blocks, without refitting them."""

from functools import lru_cache
from itertools import combinations_with_replacement
from math import ceil, factorial, fsum, prod
from statistics import fmean
from typing import Any

from orbitrisk.timeseries import crop_comparison

Data = dict[str, Any]
FIXED = crop_comparison.METHODS
METHODS = (*FIXED, "adaptive")
LAG = 2
MIN_HISTORY = 2


def choose(year: int, annual: list[Data]) -> Data:
    """One national method per campaign, with equal weight per eligible past year."""
    past = [a for a in annual if a["year"] <= year - LAG]
    history = sorted(a["year"] for a in past)
    if len(set(history)) != len(history):
        raise ValueError("Campagne de sélection dupliquée.")
    if len(past) < MIN_HISTORY:
        return dict(
            chosen="frequency",
            history=history,
            ranking=None,
            reason="Moins de deux campagnes admissibles. Repli sur la fréquence.",
        )
    ranking = {m: fmean(a["brier"][m] for a in past) for m in FIXED}
    # min returns the first exact tie, starting with the historical frequency.
    chosen = min(FIXED, key=ranking.__getitem__)
    return dict(
        chosen=chosen,
        history=history,
        ranking=ranking,
        reason="Plus faible Brier moyen sur les campagnes passées jusqu’à N−2.",
    )


@lru_cache(maxsize=7)
def _draws(size: int) -> tuple[tuple[tuple[int, ...], int], ...]:
    """All resamples of the original length, collapsed by permutation."""
    if not 2 <= size <= len(crop_comparison.YEARS):
        raise ValueError("Le contrôle par blocs exige de deux à sept campagnes.")
    result = []
    for sample in combinations_with_replacement(range(size), size):
        multiplicity = factorial(size) // prod(factorial(sample.count(i)) for i in set(sample))
        result.append((sample, multiplicity))
    return tuple(result)


def interval(annual: list[Data], method: str) -> tuple[float, float]:
    """Exact empirical 5th/95th percentiles retaining each year's paired forecasts."""
    sizes = [a["n"] for a in annual]
    totals = [a["gain"][method] * a["n"] for a in annual]
    distribution = []
    for sample, count in _draws(len(annual)):
        gain = fsum(totals[i] for i in sample) / sum(sizes[i] for i in sample)
        distribution.append((gain, count))
    distribution.sort()
    size = len(annual) ** len(annual)

    def percentile(q: int) -> float:
        rank = ceil(q * size / 100)
        offset = 0
        for value, count in distribution:
            offset += count
            if offset >= rank:
                return value
        raise ArithmeticError("Distribution par blocs incomplète.")

    return percentile(5), percentile(95)


def _score(rows: list[Data]) -> Data:
    if not rows:
        raise ValueError("Aucune récolte vérifiable dans le groupe.")
    brier = {m: fmean((r["probabilities"][m] - r["actual"]) ** 2 for r in rows) for m in METHODS}
    return dict(
        n=len(rows),
        positives=sum(r["actual"] for r in rows),
        brier=brier,
        mean={m: fmean(r["probabilities"][m] for r in rows) for m in METHODS},
        gain={m: brier["frequency"] - brier[m] for m in METHODS},
    )


def _model(method: str, stats: Data, annual: list[Data], exclusions: list[Data]) -> Data:
    gain = stats["gain"][method]
    low, high = interval(annual, method)
    years = [r["gain"][method] for r in exclusions if r["dimension"] == "year"]
    regions = [r["gain"][method] for r in exclusions if r["dimension"] == "region"]
    if method == "frequency":
        status = "reference"
    elif gain <= 0:
        status = "behind"
    elif min(low, min(years), min(regions)) <= 0:
        status = "fragile"
    else:
        status = "stable"
    return dict(
        brier=stats["brier"][method],
        gain=gain,
        low=low,
        high=high,
        mean=stats["mean"][method],
        bias=stats["mean"][method] - stats["positives"] / stats["n"],
        wins=sum(a["gain"][method] > 0 for a in annual),
        year_min=min(years),
        year_max=max(years),
        region_min=min(regions),
        region_max=max(regions),
        status=status,
    )


def _eligible(roster: list[Data]) -> list[Data]:
    seen = set()
    issued = []
    for r in roster:
        key = r["department"], r["year"]
        if key in seen:
            raise ValueError("Département et campagne dupliqués.")
        seen.add(key)
        p = r["probabilities"]
        if p is None:
            continue
        if (
            p.keys() != set(FIXED)
            or not all(type(v) in (int, float) and 0 <= v <= 1 for v in p.values())
            or (
                r["actual"] is not None
                and (type(r["actual"]) is not int or r["actual"] not in (0, 1))
            )
            or type(r["year"]) is not int
            or type(r["last_year"]) is not int
            or r["last_year"] > r["year"] - LAG
        ):
            raise ValueError("Cible, probabilités ou chronologie invalides.")
        issued.append(r)
    return issued


def evaluate(roster: list[Data]) -> Data:
    issued = _eligible(roster)
    years = sorted({r["year"] for r in issued})
    if not 2 <= len(years) <= len(crop_comparison.YEARS):
        raise ValueError("Le contrôle exige de deux à sept campagnes.")
    annual: list[Data] = []
    checked: list[Data] = []
    for year in years:
        # The decision only sees the preceding score cards, never today's outcomes.
        decision = choose(year, annual)
        group = []
        for r in issued:
            if r["year"] == year and r["actual"] is not None:
                p = r["probabilities"]
                group.append(r | dict(probabilities=p | dict(adaptive=p[decision["chosen"]])))
        annual.append(dict(year=year, **decision, **_score(group)))
        checked.extend(group)
    regions = sorted({r["region"] for r in checked})
    if len(regions) < 2:
        raise ValueError("Deux régions vérifiées au moins sont nécessaires.")
    exclusions = [
        dict(dimension=k, omitted=v, **_score([r for r in checked if r[k] != v]))
        for k, values in (("year", years), ("region", regions))
        for v in values
    ]
    stats = _score(checked)
    return dict(
        years=years,
        n=stats["n"],
        issued=len(issued),
        positives=stats["positives"],
        regions=len(regions),
        calibrated_n=sum(r["calibrated"] for r in checked),
        signal_n=sum((r["calibration_weight"] or 0) > 0 for r in checked),
        models={m: _model(m, stats, annual, exclusions) for m in METHODS},
        annual=annual,
        exclusions=exclusions,
        resamples=len(years) ** len(years),
    )
