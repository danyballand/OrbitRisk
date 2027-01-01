"""Cross two weather sources with two optical archives, keeping the forecast unit fixed."""

from calendar import monthrange
from datetime import date
from math import isfinite
from statistics import median
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import coverage, dated, frost_backtest

Data = dict[str, Any]
VARIANTS = ("base", "dense", "near", "combined")
LOCAL = ("near", "combined")
ENRICHED = ("dense", "combined")
MONTHS = (3, 4, 5, 6)


def local_station(station: Data | None, year: int) -> Data | None:
    """Use only complete calendar months, never replace an absent minimum by zero."""
    if not station:
        return None
    minima = station["minima"]
    expected = {
        m: {date(year, m, d).isoformat() for d in range(1, monthrange(year, m)[1] + 1)}
        for m in MONTHS
    }
    if not set(minima) <= set().union(*expected.values()) or not all(
        isfinite(v) for v in minima.values()
    ):
        raise ValueError("Dates ou valeurs de température locale incompatibles.")
    missing = [m for m, days in expected.items() if not days <= minima.keys()]
    return {k: station[k] for k in ("id", "name", "lat", "lon", "distance_km", "minima")} | dict(
        missing_months=missing,
        frost_dates=sorted(
            day for m in MONTHS if m not in missing for day in expected[m] if minima[day] < 0
        ),
    )


def signal(site: Data, season: Data, variant: str) -> Data:
    """A department-year is always a single example, even with multiple stations."""
    windows = season["windows"]
    base = dict(
        department=site["code"],
        year=season["year"],
        region=site["region"],
        groups=[g for w in windows for g in w["groups"][variant]],
    )
    if variant in LOCAL:
        stations = [w["local"] for w in windows if w["local"]]
        missing = {m for s in stations for m in s["missing_months"]}
        if len(stations) != len(windows):
            missing.update(MONTHS)
        return base | dict(
            station=[s["id"] for s in stations],
            weather_available=None,
            missing=sorted(missing),
            window_dates=[s["frost_dates"] for s in stations],
        )
    return base | dict(
        station=site["station"],
        weather_available=season["weather_available"],
        missing=season["incomplete_months"],
        dates=season["frost_dates"],
    )


def summarize(rows: list[Data], variant: str) -> Data:
    local = variant in LOCAL
    windows = [w for row in rows for w in row["windows"]]
    selected = [p for w in windows for p in w["pairs"][variant]]
    targets = [dict(actual=r["actual"], predictions=r["predictions"][variant]) for r in rows]
    return dict(
        seasons=len(rows),
        windows=len(windows),
        shots=sum(variant in ENRICHED or not shot["extra"] for w in windows for shot in w["shots"]),
        matched_seasons=sum(any(w["pairs"][variant] for w in r["windows"]) for r in rows),
        timely_seasons=None
        if local
        else sum(any(w["timely_ids"][variant] for w in r["windows"]) for r in rows),
        pairs=len(selected),
        extra_pairs=sum(p["extra"] for p in selected),
        **{
            panel: None if local and panel == "dated" else frost_backtest.evaluate(targets, panel)
            for panel in frost_backtest.PANELS
        },
    )


def comparison(rows: list[Data]) -> Data:
    windows = [w for r in rows for w in r["windows"] if w["local"]]
    complete = [
        w for w in windows if not w["local"]["missing_months"] and not w["synop"]["missing_months"]
    ]
    different = [w for w in complete if w["local"]["frost_dates"] != w["synop"]["frost_dates"]]
    return dict(
        locations=len(windows),
        complete=len(complete),
        different=len(different),
        nearer=sum(w["local"]["distance_km"] < w["synop"]["distance_km"] for w in windows),
        **{
            k + "_median_km": median(w[k]["distance_km"] for w in windows) if windows else None
            for k in ("synop", "local")
        },
    )


def run(sites: list[Data], snapshot: harvest.Snapshot, versions: Data) -> tuple[Data, Data]:
    records = {(r.department, r.year): r for r in snapshot.records if r.crop == "wine"}
    seasons = {(s["code"], r["year"]): r for s in sites for r in s["seasons"]}
    if len(seasons) != sum(len(s["seasons"]) for s in sites):
        raise ValueError("Campagne départementale dupliquée.")
    fits: Data = {}
    for variant in VARIANTS:
        signals = [signal(s, r, variant) for s in sites for r in s["seasons"]]
        predictions, fits[variant] = frost_backtest.predict(signals, records, versions)
        for key, season in seasons.items():
            empty = dict(
                weather=None,
                imagery=None,
                train_n=0,
                last_year=None,
                reason="Campagne historique antérieure à la période de test.",
            )
            p: Data = (
                predictions.pop(key)
                if key[1] in coverage.YEARS
                else {panel: empty for panel in frost_backtest.PANELS}
            )
            if variant in LOCAL:
                p["dated"] = None
            season.setdefault("predictions", {})[variant] = p
        if predictions:
            raise ValueError("Prévisions sans campagne.")
    # Join held-out harvests only after the four sets of predictions have been made.
    for key, season in seasons.items():
        label = dated.label(records[key], records, versions, None) if key in records else None
        season.update(
            actual=label["actual"] if label else None,
            change_pct=label["change_pct"] if label else None,
        )
        for w in season["windows"]:
            del w["groups"]
    return {v: summarize(list(seasons.values()), v) for v in VARIANTS}, fits
