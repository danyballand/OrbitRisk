"""Offline July replay. Build each environment before looking at any harvest."""

from datetime import date
from statistics import fmean
from typing import Any

from orbitrisk.catalog import coverage, harvest
from orbitrisk.catalog import training as environment
from orbitrisk.timeseries import fields, signal_features, training

Data = dict[str, Any]
Values = dict[str, float | None]
YEARS = range(2014, 2026)
CROPS = dict(harvest.LABELS)
_WEATHER = {
    "temp_c": "Température moyenne de janvier à mai (°C)",
    "rain_mm": "Pluie de janvier à mai (mm)",
    "deficit_mm": "Déficit hydrique de janvier à mai (mm)",
    "solar_kwh_m2_day": "Rayonnement moyen de janvier à mai (kWh/m²/j)",
    "temp_last_c": "Température de mai (°C)",
    "rain_last_mm": "Pluie de mai (mm)",
    "temp_anomaly": "Écart de température de mars à mai (°C)",
    "rain_anomaly": "Écart de pluie de mars à mai (mm)",
    "frost": "Gel de mars à mai, minimum < 0 °C (j)",
    "hot": "Chaleur de janvier à mai, maximum ≥ 30 °C (j)",
    "hot_streak": "Plus longue série à ≥ 30 °C de janvier à mai (j)",
    "heavy_rain": "Pluies ≥ 20 mm par jour de janvier à mai (j)",
}
_MODIS = {
    "ndvi": "NDVI de mai",
    "ndvi_delta": "Variation du NDVI d’avril à mai",
    "ndvi_anomaly": "Écart du NDVI de mai",
    "growth_anomaly": "Écart de variation du NDVI d’avril à mai",
}
_WATER = {
    "soil_mm": "Eau du sol en mai (mm)",
    "soil_anomaly": "Écart d’eau du sol en mai (mm)",
    "soil_change_anomaly": "Écart de variation de l’eau du sol de mars à mai (mm)",
    "root_pct": "Saturation racinaire de mai (%)",
    "root_anomaly": "Écart de saturation racinaire de mai (points)",
}
WEATHER = tuple(_WEATHER)
LABELS = _WEATHER | _MODIS | _WATER
FEATURES = tuple(LABELS)


def _weather(code: str, year: int) -> Values:
    monthly = environment.load().tables["weather"]
    daily, _ = signal_features._tables()
    months = [monthly[code, year, m] for m in range(1, 6)]
    x: Values = {}
    if all(training._valid("weather", row) for row in months):
        keys = [k for k, _, _ in training.COLUMNS["weather"]]
        values = training._values("weather", months)
        x.update({k: round(v, 6) for k, v in zip(keys, values, strict=True)})
    springs = [[monthly[code, y, m] for m in (3, 4, 5)] for y in range(year - 5, year + 1)]
    if all(training._valid("weather", row) for spring in springs for row in spring):
        stats = [training._values("weather", spring) for spring in springs]
        for i, key in enumerate(("temp_anomaly", "rain_anomaly")):
            x[key] = round(stats[-1][i] - fmean(s[i] for s in stats[:-1]), 6)
    events = [daily[code, year, m] for m in range(1, 6)]
    x.update(
        frost=sum(s["frost"] for s in events[2:]),
        hot=sum(s["hot"] for s in events),
        hot_streak=events[-1]["hot_streak"],
        heavy_rain=sum(s["heavy_rain"] for s in events),
    )
    return x


def _modis(code: str, year: int) -> Values:
    observations = environment.load().tables["ndvi"]

    def valid(y: int) -> bool:
        return training._valid("ndvi", observations[code, y, 4]) and signal_features._vegetation(
            observations[code, y, 5]
        )

    if not valid(year):
        return {}
    may = observations[code, year, 5]
    x: Values = dict(ndvi=may["ndvi"], ndvi_delta=may["delta"])
    previous = [observations[code, y, 5] for y in range(year - 5, year) if valid(y)]
    if len(previous) >= 3:
        for column, key in (("ndvi", "ndvi_anomaly"), ("delta", "growth_anomaly")):
            x[key] = round(may[column] - fmean(r[column] for r in previous), 6)
    return x


def _water(code: str, year: int) -> Values:
    daily, water = signal_features._tables()
    dates = range(year - 5, year + 1)
    roots = [daily[code, y, 5]["soil"] for y in dates]
    x: Values = dict(
        root_pct=round(100 * roots[-1], 4),
        root_anomaly=round(100 * (roots[-1] - fmean(roots[:-1])), 4),
    )

    def valid(r: Data) -> bool:
        return bool(r["coverage"] >= training.MIN_COVERAGE and r["soil_mm"] is not None)

    may = [water[code, y, 5] for y in dates]
    march = [water[code, y, 3] for y in dates]
    if valid(may[-1]):
        x["soil_mm"] = may[-1]["soil_mm"]
    if all(map(valid, may)):
        x["soil_anomaly"] = round(may[-1]["soil_mm"] - fmean(m["soil_mm"] for m in may[:-1]), 6)
        if all(map(valid, march)):
            delta = [b["soil_mm"] - a["soil_mm"] for a, b in zip(march, may, strict=True)]
            x["soil_change_anomaly"] = round(delta[-1] - fmean(delta[:-1]), 6)
    return x


def _features(code: str, year: int) -> tuple[Values, str | None]:
    x = _weather(code, year) | _modis(code, year) | _water(code, year)
    missing = [
        label
        for group, label in (
            (_WEATHER, "la météo"),
            (_MODIS, "la végétation MODIS"),
            (_WATER, "l’eau du sol"),
        )
        if any(x.get(k) is None for k in group)
    ]
    reason = (
        "Mesures ou historique insuffisants pour " + ", ".join(missing) + "." if missing else None
    )
    return {k: x.get(k) for k in FEATURES}, reason


def observations() -> list[Data]:
    """Keep the entire grid, even when a crop, an input or its verification is missing."""
    names = {s["code"]: s["name"] for s in coverage.report()["sites"]}
    if names.keys() != harvest.DEPARTMENTS or names.keys() != fields.REGIONS.keys():
        raise ValueError("Grille des départements incompatible.")
    grid = {(code, year): _features(code, year) for year in YEARS for code in sorted(names)}
    data, _ = harvest.load()
    rows = []
    for crop in CROPS:
        records = {(r.department, r.year): r for r in data.records if r.crop == crop}
        history = {key: v for key, r in records.items() if (v := r.yield_ha) is not None}
        for (code, year), (features, reason) in grid.items():
            previous = records.get((code, year - 2))
            area = previous.area if previous else None
            if previous:
                published = data.sources[previous.source].published
                if published and published >= date(year, 7, 1):
                    area = None
            current = records.get((code, year))
            outcome = training._outcomes(current, history) if current else {}
            rows.append(
                dict(
                    crop=crop,
                    department=code,
                    region=fields.REGIONS[code],
                    name=names[code],
                    year=year,
                    actual=outcome.get("drop_10"),
                    change_pct=outcome.get("change_pct"),
                    area_ha=outcome.get("area"),
                    reference_ha=area,
                    features=features.copy(),
                    reason=reason,
                )
            )
    return rows
