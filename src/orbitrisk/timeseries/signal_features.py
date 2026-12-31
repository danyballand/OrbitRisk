"""Issue-date predictors built exclusively from environmental observations."""

from functools import cache
from statistics import fmean
from typing import Any

from orbitrisk.catalog import daily_signals, harvest, season, soil_water
from orbitrisk.catalog import training as environment
from orbitrisk.timeseries import alert_models, backtest, season_backtest, training

Data = dict[str, Any]
Key = tuple[str, int, int]
COLUMNS = {
    "base": training.COLUMNS["weather"] + training.COLUMNS["ndvi"],
    "anomaly": (
        ("ndvi_anomaly", "Écart du NDVI", ""),
        ("growth_anomaly", "Écart de variation mensuelle du NDVI", ""),
    ),
    "water": (
        ("soil_mm", "Eau du sol modélisée", "mm"),
        ("soil_anomaly", "Écart du stock d’eau", "mm"),
        ("root_pct", "Saturation racinaire", "%"),
        ("root_anomaly", "Écart de saturation", "points"),
    ),
    "events": (
        ("frost", "Gel depuis mars · min. < 0 °C", "j"),
        ("hot", "Chaleur · max. ≥ 30 °C", "j"),
        ("hot_streak", "Plus longue série à ≥ 30 °C", "j"),
        ("heavy_rain", "Fortes pluies ≥ 20 mm", "j"),
    ),
    "parcel": (
        ("parcel_ndvi", "NDVI sur la culture", ""),
        ("parcel_ndmi", "NDMI sur la culture", ""),
    ),
}
FEATURES = [
    dict(group=group, key=key, label=label, unit=unit)
    for group, columns in COLUMNS.items()
    for key, label, unit in columns
]
BASE = [f["key"] for f in FEATURES if f["group"] == "base"]
FULL = [f["key"] for f in FEATURES if f["group"] != "parcel"]
PANELS = {
    "country": {
        "base": BASE,
        **{g: BASE + [k for k, _, _ in COLUMNS[g]] for g in ("anomaly", "water", "events")},
        "full": FULL,
    },
    "pilot": {"full": FULL, "parcel": [f["key"] for f in FEATURES]},
}


@cache
def _tables() -> tuple[dict[Key, Data], dict[Key, Data]]:
    def index(rows: list[Data]) -> dict[Key, Data]:
        return {(r["department"], r["year"], r["month"]): r for r in rows}

    return index(daily_signals.load()["rows"]), index(soil_water.load()["records"])


def _vegetation(row: Data) -> bool:
    return (
        training._valid("ndvi", row)
        and row["delta"] is not None
        and (row["pair_coverage"] or 0) >= training.MIN_COVERAGE
        and row["pair_samples"] >= training.MIN_SAMPLES
    )


def enrich(
    code: str,
    year: int,
    end: int,
    daily: dict[Key, Data],
    water: dict[Key, Data],
    vegetation: dict[Key, Data],
) -> tuple[Data, list[int]]:
    """Compare the same calendar month against prior years, using no harvest labels."""
    period = [daily[code, year, m] for m in range(1, end + 1)]
    last = period[-1]
    dates = range(year - 5, year)
    years = [y for y in dates if _vegetation(vegetation[code, y, end])]
    stores = [water[code, y, end] for y in dates]
    current = water[code, year, end]
    if (
        len(years) < 3
        or current["coverage"] < training.MIN_COVERAGE
        or current["soil_mm"] is None
        or any(s["coverage"] < training.MIN_COVERAGE or s["soil_mm"] is None for s in stores)
    ):
        return {}, years
    ndvi = vegetation[code, year, end]
    prior = [vegetation[code, y, end] for y in years]
    return dict(
        ndvi_anomaly=round(ndvi["ndvi"] - fmean(s["ndvi"] for s in prior), 6),
        growth_anomaly=round(ndvi["delta"] - fmean(s["delta"] for s in prior), 6),
        soil_mm=current["soil_mm"],
        soil_anomaly=round(current["soil_mm"] - fmean(s["soil_mm"] for s in stores), 6),
        root_pct=round(100 * last["soil"], 4),
        root_anomaly=round(
            100 * (last["soil"] - fmean(daily[code, y, end]["soil"] for y in dates)), 4
        ),
        frost=sum(s["frost"] for s in period[2:]),
        hot=sum(s["hot"] for s in period),
        hot_streak=last["hot_streak"],
        heavy_rain=sum(s["heavy_rain"] for s in period),
    ), years


def dataset(crop: harvest.Crop, month: int) -> Data:
    if month not in alert_models.MONTHS:
        raise ValueError("Échéance inconnue.")
    options = backtest.Options(crop=crop, target="drop_10", features="satellite", lag=2)
    data = training.build(options.snapshot(month, 2019))
    alert_models._notices(data["rows"], month)
    if [f["key"] for f in data["features"]] != BASE:
        raise ValueError("Variables de référence incompatibles.")
    daily, water = _tables()
    ndvi = environment.load().tables["ndvi"]
    points = daily_signals.load()["sources"]["points"]
    pilot = season.report(crop) if crop in ("wheat", "wine") else None
    scenes = season_backtest._signals(pilot["sites"]) if pilot else {}
    names = {s["code"]: s["name"] for s in pilot["sites"]} if pilot else {}
    end = month - 2
    for row in data["rows"]:
        row["pilot"] = False
        if not row["eligible"]:
            continue
        code, year = row["department"], row["year"]
        extra, previous = enrich(code, year, end, daily, water, ndvi)
        if not extra:
            row["eligible"] = False
            row["reasons"].append("environment_history")
            continue
        row.update(
            x={**row["x"], **extra},
            ndvi_years=previous,
            site=names.get(code),
            lat=points[code]["lat"],
            lon=points[code]["lon"],
        )
        scene = scenes.get((code, year), {})
        values = {f"parcel_{k}": scene.get(f"{k}_{end}") for k in ("ndvi", "ndmi")}
        if all(v is not None for v in values.values()):
            row.update(pilot=True, parcel=values)
    data["rows"].sort(key=lambda r: (r["year"], r["department"]))
    data["sources"].update(
        water=soil_water.load()["meta"],
        daily=daily_signals.load()["sources"],
        season=dict(version=pilot["version"], sources_sha256=pilot["sources_sha256"])
        if pilot
        else None,
    )
    return data
