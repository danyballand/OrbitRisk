"""Measure four spring exposures without filling missing hours or crossing an issue date."""

from datetime import date, timedelta
from math import fsum, isfinite
from typing import Any

from orbitrisk.timeseries import spring, wine_calendar

Data = dict[str, Any]
MIN_COVERAGE = 0.95
HEAT_C = 30.0
DRY_MM = 1.0
HEAVY_MM = 20.0
WINDOW = 5
GROUPS = {
    "frost": ["frost_days", "late_frost"],
    "dry": ["dry_days", "dry_spell", "hot_dry_days"],
    "heat": ["heat_days", "heat_spell", "hot_dry_days"],
    "rain": ["heavy_days", "peak5_mm"],
}
FULL = list(dict.fromkeys(k for columns in GROUPS.values() for k in columns))
# The reference counts warm days from 25 °C and accepts some incomplete days.
# Keep separate names for its variables, including its legacy frost count.
MODELS = {
    "frequency": [],
    "weather": ["raw_" + k for k in spring.WEATHER],
    "frost": GROUPS["frost"],
    "multi": FULL,
    **{"no_" + g: [k for k in FULL if k not in members] for g, members in GROUPS.items()},
}


def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    """Half-open runs. A gap breaks a spell even when both its neighbours qualify."""
    result = []
    start = None
    for i, active in enumerate([*flags, False]):
        if active and start is None:
            start = i
        if not active and start is not None:
            result.append((start, i))
            start = None
    return result


def _check(days: list[Data], year: int, horizon: int) -> None:
    start = date(year, 3, 1)
    if (
        horizon not in wine_calendar.HORIZONS
        or len(days) != (date(year, horizon - 1, 1) - start).days
    ):
        raise ValueError("Échéance ou longueur de série incompatible.")
    for i, d in enumerate(days):
        if d["date"] != (start + timedelta(days=i)).isoformat():
            raise ValueError("Calendrier du printemps invalide.")
        low, high, rain = d["tmin_c"], d["tmax_c"], d["rain_mm"]
        if (
            (low is None) != (high is None)
            or (low is not None and not -70 <= low <= high <= 60)
            or (rain is not None and (not isfinite(rain) or rain < 0))
            or ((low is not None) != (d["temp_valid"] == 8))
            or ((rain is not None) != (d["rain_valid"] == 8))
        ):
            raise ValueError("Mesures journalières incohérentes.")
    if days[-1]["rain_mm"] is not None or days[-1]["rain_valid"]:
        raise ValueError("Le cumul du dernier jour suppose le mois suivant.")


def measure(raw: Data) -> Data:
    days = raw["days"]
    _check(days, raw["year"], raw["horizon"])
    n = len(days)
    temp_n = sum(d["tmin_c"] is not None for d in days)
    rain_n = sum(d["rain_mm"] is not None for d in days[:-1])
    coverage = dict(temp_pct=round(100 * temp_n / n, 2), rain_pct=round(100 * rain_n / (n - 1), 2))
    if temp_n < MIN_COVERAGE * n or rain_n < MIN_COVERAGE * (n - 1):
        return dict(
            **coverage,
            observed=None,
            reason=("Moins de 95 % de journées complètes pour la température ou la pluie."),
        )
    dates = [d["date"] for d in days]
    rain = [d["rain_mm"] for d in days]
    frost = [d["tmin_c"] is not None and d["tmin_c"] < 0 for d in days]
    heat = [d["tmax_c"] is not None and d["tmax_c"] >= HEAT_C for d in days]
    dry = [v is not None and v < DRY_MM for v in rain]
    heavy = [v is not None and v >= HEAVY_MM for v in rain]
    dry_runs = _runs(dry)
    start, end = max(dry_runs, key=lambda pair: pair[1] - pair[0], default=(0, 0))
    spells = _runs(heat)
    totals = [
        (i, round(fsum(rain[i : i + WINDOW]), 3))
        for i in range(n - WINDOW)
        if all(v is not None for v in rain[i : i + WINDOW])
    ]
    if not totals:
        return dict(**coverage, observed=None, reason="Aucun cumul de cinq jours complet.")
    peak, amount = max(totals, key=lambda item: item[1])
    # Ties are settled by the earliest complete interval. Episodes are measured within
    # the visible time window, with no look-ahead to complete an ongoing dry spell.
    indicators = dict(
        frost_days=sum(frost),
        late_frost=sum(frost[31:]),
        heat_days=sum(heat),
        heat_spell=max((b - a for a, b in spells), default=0),
        dry_days=sum(dry),
        dry_spell=end - start,
        heavy_days=sum(heavy),
        peak5_mm=amount,
        hot_dry_days=sum(sum(heat[a:b]) for a, b in dry_runs if b - a >= WINDOW),
    )
    flags = dict(frost=frost, heat=heat, dry=dry, rain=heavy)
    observed = dict(
        **coverage,
        series_key=f"{raw['station']}-{raw['year']}-{raw['horizon']}",
        x=indicators,
        through=dates[-1],
        rain_through=dates[-2],
        dry_start=dates[start] if end else None,
        dry_end=dates[end - 1] if end else None,
        rain_start=dates[peak],
        rain_end=dates[peak + WINDOW - 1],
        dates={name: [dates[i] for i, v in enumerate(flag) if v] for name, flag in flags.items()},
    )
    return dict(**coverage, observed=observed, reason=None)
