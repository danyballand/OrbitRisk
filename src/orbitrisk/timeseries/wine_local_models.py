"""Refit matched weather and retrospective environmental models outside each test region."""

from datetime import date
from functools import cache
from statistics import fmean, median
from typing import Any

from orbitrisk.catalog import daily_signals, soil_water, spring_weather
from orbitrisk.catalog import training as environment
from orbitrisk.timeseries import (
    alert_models,
    coverage,
    dated,
    local_climate,
    phenology_models,
    signal_features,
    spring,
    training,
    wine_calendar,
    wine_models,
)

Data = dict[str, Any]
ANOMALIES = ["delta_" + k for k in spring.WEATHER if k != "frost_days"]
FROST = ["delta_frost_days", "late_frost", "frost_spell", "last_frost"]
LOCAL = [*spring.WEATHER, *ANOMALIES, *FROST]
SOIL = ["soil_mm", "soil_anomaly", "root_pct", "root_anomaly"]
VEGETATION = ["ndvi_anomaly", "growth_anomaly"]
MODELS = {
    "dated": {
        "raw": spring.WEATHER,
        "anomaly": spring.WEATHER + ANOMALIES,
        "frost": spring.WEATHER + FROST,
        "local": LOCAL,
    },
    "extended": {
        "raw": spring.WEATHER,
        "local": LOCAL,
        "soil": LOCAL + SOIL,
        "vegetation": LOCAL + VEGETATION,
        "combined": LOCAL + SOIL + VEGETATION,
    },
}


def _frost(months: list[Data]) -> tuple[list[str], dict[str, int]]:
    dates: list[str] = []
    for m in months:
        frost = m["frost_dates"]
        if (
            len(frost) != m["frost_days"]
            or frost != sorted(set(frost))
            or any(
                date.fromisoformat(d).isoformat() != d or d[:7] != f"{m['year']}-{m['month']:02d}"
                for d in frost
            )
        ):
            raise ValueError("Dates et nombre de jours de gel incompatibles.")
        dates.extend(frost)
    march = date(months[0]["year"], 3, 1)
    return dates, dict(
        late_frost=sum(d[5:7] >= "04" for d in dates),
        frost_spell=spring_weather._spell(dates),
        last_frost=(date.fromisoformat(dates[-1]) - march).days + 1 if dates else 0,
    )


def _station_features(weather: Data, station: str, year: int, cutoff: date) -> Data:
    """Compare homologous springs at one station, using editions known by the issue date."""
    key = f"{station}-{year}"
    if key not in weather:
        raise ValueError("Station ou année absente de l’archive.")
    current = wine_calendar.project(weather, station, year, cutoff)
    if current["reason"]:
        raise ValueError("Météo de la prévision d’origine indisponible.")
    # The source record starts in March. Do not read the month following M−2.
    dates, frost = _frost(weather[key]["months"][: cutoff.month - 4])
    history = {}
    for y in range(max(coverage.START, year - local_climate.WINDOW), year):
        if f"{station}-{y}" not in weather:
            continue
        row = wine_calendar.project(weather, station, y, cutoff)
        if not row["reason"]:
            history[y] = row
    x = current["features"] | frost
    if len(history) >= local_climate.MIN_HISTORY:
        for k in spring.WEATHER:
            x["delta_" + k] = x[k] - median(r["features"][k] for r in history.values())
    return dict(
        years=list(history),
        frost_dates=dates,
        x=x,
        current_available=current["available"],
        available=max([current["available"], *(r["available"] for r in history.values())]),
    )


def _retrospective(code: str, year: int, month: int) -> tuple[Data, list[int]]:
    """Keep these undated editions out of the dated weather design and its selection."""
    daily, water = signal_features._tables()
    ndvi = environment.load().tables["ndvi"]
    key = (code, year, month)
    prior = range(year - 5, year)
    if signal_features._vegetation(ndvi[key]):
        features, years = signal_features.enrich(code, year, month, daily, water, ndvi)
        if features:
            return {k: features[k] for k in SOIL + VEGETATION} | dict(ndvi=ndvi[key]["ndvi"]), years
    else:
        years = [y for y in prior if signal_features._vegetation(ndvi[code, y, month])]
    # Preserve valid measurements for display only, without filling an incomplete feature set.
    x: Data = {}
    if training._valid("ndvi", ndvi[key]):
        x["ndvi"] = ndvi[key]["ndvi"]
    root = daily[key]["soil"]
    x["root_pct"] = round(100 * root, 4)
    x["root_anomaly"] = round(100 * (root - fmean(daily[code, y, month]["soil"] for y in prior)), 4)
    if water[key]["coverage"] >= training.MIN_COVERAGE:
        x["soil_mm"] = water[key]["soil_mm"]
        stores = [water[code, y, month] for y in prior]
        if all(r["coverage"] >= training.MIN_COVERAGE for r in stores):
            x["soil_anomaly"] = round(x["soil_mm"] - fmean(r["soil_mm"] for r in stores), 6)
    return x, years


def _reason(row: Data, panel: str) -> str | None:
    if len(row["years"]) < local_climate.MIN_HISTORY:
        return "Moins de trois printemps valides sur les cinq précédents à cette station."
    if panel == "extended":
        if not all(k in row["x"] for k in SOIL):
            return "Série hydrique incomplète pour le mois ou sa référence."
        if not all(k in row["x"] for k in VEGETATION):
            return "Mois MODIS incomplet ou moins de trois années de référence valides."
    return None


def _fit(panel: str, train: list[Data], test: list[Data]) -> Data:
    """Share one training roster, one test pool and one abstention rule within a panel."""
    history = [r for r in train if not _reason(r, panel)]
    batch = [r for r in test if not _reason(r, panel)]
    years = sorted({r["year"] for r in history})
    info = dict(train_n=len(history), last_year=years[-1] if years else None)
    reason = None
    if len(history) < dated.MIN_TRAIN or len(years) < 2 or {r["y"] for r in history} != {0, 1}:
        reason = "Historique insuffisant pour ajuster les modèles."
    elif not batch:
        reason = "Aucun département admissible pour cette région et cette date."
    for row in test:
        row[panel] = info | dict(probabilities=None, reason=_reason(row, panel) or reason)
    models = {}
    if reason is None:
        for row in batch:
            row[panel]["probabilities"] = {}
        for name, keys in MODELS[panel].items():
            values, models[name] = phenology_models._predict(keys, history, batch)
            for row, p in zip(batch, values, strict=True):
                if not 0 <= p <= 1:
                    raise ValueError("Probabilité hors limites.")
                row[panel]["probabilities"][name] = p

    columns = LOCAL if panel == "dated" else MODELS["extended"]["combined"]
    return info | dict(
        reason=reason,
        train_years=years,
        train_positives=sum(r["y"] for r in history),
        train_indices=[i for i, r in enumerate(train) if not _reason(r, panel)],
        train_sha256=alert_models._digest(
            [
                [r["department"], r["year"], r["available"], r["y"], *[r["x"][k] for k in columns]]
                for r in history
            ]
        ),
        columns=columns,
        train_available=max((r["available"] for r in history), default=None),
        test_departments=[r["department"] for r in batch],
        models=models,
    )


def replay(folds: list[Data], weather: Data) -> tuple[list[Data], list[Data]]:
    """Reuse only prior training labels and dated inputs. Join final harvests downstream."""
    import sklearn

    @cache
    def station_data(station: str, year: int, cutoff: date) -> Data:
        return _station_features(weather, station, year, cutoff)

    surveys = cache(_retrospective)
    stations: dict[str, str] = {}

    def prepare(row: Data, cutoff: date) -> Data:
        station, year, code = row["station"], row["year"], row["department"]
        if stations.setdefault(code, station) != station:
            raise ValueError("Changement de station au cours du test.")
        climate = station_data(station, year, cutoff)
        if row["available"] < climate["current_available"] or any(
            row["x"][k] != climate["x"][k] for k in spring.WEATHER
        ):
            raise ValueError("Référence météo non reproduite.")
        extra, previous = surveys(code, year, cutoff.month - 2)
        return dict(
            department=code,
            year=year,
            station=station,
            available=max(row["available"], climate["available"]),
            years=climate["years"],
            frost_dates=climate["frost_dates"],
            ndvi_years=previous,
            x=climate["x"] | extra,
        )

    versions = dict(
        training=environment.load().version,
        daily_signals=daily_signals.load()["version"],
        soil_water=soil_water.load()["version"],
    )
    forecasts, audits = [], []
    seen = set()
    for fold in folds:
        wine_models._validate(fold, "weather", spring.WEATHER)
        stamp, region = fold["as_of"], fold["region"]
        if (stamp, region) in seen:
            raise ValueError("Ajustement régional dupliqué.")
        seen.add((stamp, region))
        cutoff = date.fromisoformat(stamp)
        header = dict(region=region, as_of=stamp, horizon=fold["horizon"])
        train = [prepare(r, cutoff) | dict(y=r["y"]) for r in fold["train"]]
        test = [prepare(r, cutoff) | header for r in fold["test"]]
        details = {panel: _fit(panel, train, test) for panel in MODELS}
        audits.append(
            header
            | dict(sklearn=sklearn.__version__, C=phenology_models.C, versions=versions, **details)
        )
        forecasts.extend(test)
    return forecasts, audits
