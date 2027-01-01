"""Indicative crop windows and within-department, strictly historical anomalies."""

from functools import cache
from statistics import fmean
from typing import Any

from orbitrisk.catalog import daily_signals, degree_days, harvest, soil_water
from orbitrisk.catalog import training as environment
from orbitrisk.timeseries import alert_models, backtest, signal_features, training

Data = dict[str, Any]
Key = tuple[str, int, int]

# These are fixed experimental windows, not observed dates of emergence or harvest.
CALENDARS: dict[str, Data] = {
    "wheat": dict(start=3, base_c=0, label="Blé tendre · reprise de printemps"),
    "wine": dict(start=4, base_c=10, label="Vigne · début du cycle végétatif"),
    "maize": dict(start=4, base_c=6, label="Maïs grain · semis de printemps"),
    "potato": dict(start=4, base_c=5, label="Pomme de terre · plantation de printemps"),
    "carrot": dict(start=2, base_c=5, label="Carotte · scénario de semis précoce"),
}
CONTEXT = ["early_water", "early_rain", "early_temp"]
WINDOW = ["heat_anomaly", "water_anomaly", "rain_anomaly", "frost_anomaly", "deficit_anomaly"]
GREEN = ["ndvi_level", "ndvi_mean", "ndvi_slope", "ndvi_min"]


def fields(crop: harvest.Crop, month: int) -> dict[str, list[str]]:
    active = month - 2 >= CALENDARS[crop]["start"]
    climate = CONTEXT + (WINDOW if active else [])
    return dict(base=signal_features.BASE, calendar=climate, trajectory=climate + GREEN)


def vegetation(
    table: dict[Key, Data],
    code: str,
    year: int,
    end: int,
    start: int,
) -> tuple[list[Data], Data]:
    """Never interpolate missing pixels or compress time across a gap."""
    series = []
    anomalies = {}
    for m in range(1, end + 1):
        history = [table[code, y, m] for y in range(environment.YEARS.start, year)]
        values = [r["ndvi"] for r in history if training._valid("ndvi", r)]
        normal = round(fmean(values), 6) if len(values) >= 3 else None
        current = table[code, year, m]
        ndvi = current["ndvi"] if training._valid("ndvi", current) else None
        series.append(dict(month=m, ndvi=ndvi, normal=normal, years=len(values), active=m >= start))
        if normal is not None and ndvi is not None:
            anomalies[m] = ndvi - normal
    # Keep up to two pre-window observations for the spring transition. Before opening,
    # use the available winter profile. The time axis is the calendar month.
    begin = max(1, start - 2) if end >= start else 1
    months = [m for m in anomalies if m >= begin]
    if end not in months or len(months) < 2:
        return series, {}
    avg = fmean(months)
    trend = sum((m - avg) * anomalies[m] for m in months) / sum((m - avg) ** 2 for m in months)
    return series, dict(
        ndvi_level=round(anomalies[end], 6),
        ndvi_mean=round(fmean(anomalies[m] for m in months), 6),
        ndvi_slope=round(trend, 6),
        ndvi_min=round(min(anomalies[m] for m in months), 6),
    )


@cache
def _monthly() -> dict[Key, Data]:
    weather = environment.load().tables["weather"]
    daily, water = signal_features._tables()
    totals = degree_days.load()["totals"]
    result = {}
    for key, r in daily.items():
        code, year, month = key
        w, stock = weather[key], water[key]
        if (
            not training._valid("weather", w)
            or stock["coverage"] < training.MIN_COVERAGE
            or stock["soil_mm"] is None
        ):
            continue
        index = (year - daily_signals.YEARS.start) * len(daily_signals.MONTHS) + month - 1
        result[key] = dict(
            heat=totals[code][index],
            rain=w["rain"],
            water=stock["soil_mm"],
            temp=w["temp"],
            deficit=w["deficit"],
            frost=r["frost"],
        )
    return result


def climate(
    table: dict[Key, Data],
    code: str,
    year: int,
    end: int,
    start: int,
    base: int,
) -> Data:
    """Compare equal-length windows, excluding the current season from the reference."""
    idx = degree_days.BASES.index(base)
    totals = []
    for y in range(environment.YEARS.start, year + 1):
        if any((code, y, m) not in table for m in range(1, end + 1)):
            continue
        early = [table[code, y, m] for m in range(1, min(start, end + 1))]
        active = [table[code, y, m] for m in range(start, end + 1)]
        stats = dict(
            early_water=fmean(r["water"] for r in early),
            early_rain=sum(r["rain"] for r in early),
            early_temp=fmean(r["temp"] for r in early),
        )
        if active:
            stats.update(
                heat_anomaly=sum(r["heat"][idx] for r in active),
                water_anomaly=fmean(r["water"] for r in active),
                rain_anomaly=sum(r["rain"] for r in active),
                frost_anomaly=sum(r["frost"] for r in active),
                deficit_anomaly=sum(r["deficit"] for r in active),
            )
        if y != year:
            totals.append(stats)
            continue
        if len(totals) < 5:
            return {}
        x: Data = dict.fromkeys(WINDOW)
        x.update({k: round(value - fmean(r[k] for r in totals), 6) for k, value in stats.items()})
        heat = stats.get("heat_anomaly")
        x.update(heat=round(heat, 6) if heat is not None else None, climate_years=len(totals))
        return x
    return {}


def dataset(crop: harvest.Crop, month: int) -> Data:
    if month not in alert_models.MONTHS:
        raise ValueError("Échéance inconnue.")
    options = backtest.Options(crop=crop, target="drop_10", features="satellite", lag=2)
    data = training.build(options.snapshot(month, 2019))
    alert_models._notices(data["rows"], month)
    calendar = CALENDARS[crop]
    table = environment.load().tables["ndvi"]
    for row in data["rows"]:
        if not row["eligible"]:
            continue
        args = (row["department"], row["year"], month - 2, calendar["start"])
        series, green = vegetation(table, *args)
        weather = climate(_monthly(), *args, calendar["base_c"])
        if not green or not weather:
            row["eligible"] = False
            row["reasons"].append("trajectory" if not green else "climate_history")
            continue
        row.update(series=series, x={**row["x"], **weather, **green})
    data["sources"].update(
        daily=daily_signals.load()["sources"],
        water=soil_water.load()["meta"],
        daily_sha256=daily_signals.load()["version"],
        water_sha256=soil_water.load()["version"],
        thermal_sha256=degree_days.load()["version"],
        environment_sha256=data["environment_sha256"],
        harvest_sha256=data["harvest_sha256"],
    )
    return data
