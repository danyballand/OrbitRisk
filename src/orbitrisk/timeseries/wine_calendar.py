"""Reissue wine forecasts on each first of May to August with time and region holdouts."""

from calendar import monthrange
from datetime import UTC, date, datetime
from math import isfinite
from typing import Any

from orbitrisk.catalog import harvest, spring_weather
from orbitrisk.catalog.parcel_sites import SITES
from orbitrisk.timeseries import backtest, coverage, dated, fields, local_climate, spring

Data = dict[str, Any]
HORIZONS = (5, 6, 7, 8)
METHODS = {"weather": spring.WEATHER}


def project(weather: dict[str, Data], station: str, year: int, cutoff: date) -> Data:
    """Use March to M−2 only, with the same last month for test and historical years."""
    if cutoff.month not in HORIZONS or cutoff.day != 1 or year > cutoff.year:
        raise ValueError("Échéance ou campagne incompatible.")
    final = cutoff.month - 2
    expected = tuple(range(3, final + 1))
    row = weather[f"{station}-{year}"]
    months = row["months"][: len(expected)]
    if (
        row["station"] != station
        or row["year"] != year
        or [(m["year"], m["month"]) for m in months] != [(year, m) for m in expected]
    ):
        raise ValueError("Station ou période météo incohérente.")

    stamps = [row["station_available"]]
    periods = []
    for m in months:
        month = m["month"]
        boundary = datetime(year, month + 1, 1, tzinfo=UTC)
        through = boundary - spring_weather.STEP
        source = m["source"]
        if source["observed_through"] != through.isoformat():
            raise ValueError("Période de l’archive SYNOP incompatible.")
        modified = datetime.fromisoformat(source["modified"]) if source["modified"] else None
        if modified and modified < through:
            raise ValueError("Édition météo antérieure à sa mesure.")
        stamp = source["available"]
        if stamp and date.fromisoformat(stamp) < through.date():
            raise ValueError("Publication météo antérieure à sa mesure.")
        stamps.extend([m["available"], stamp, modified.date().isoformat() if modified else None])

        # An internal month's 00 UTC closing value comes from the next month's archive.
        # Its version is checked by the next iteration. Never use it on the final month.
        period = m | m["through_midnight"] if month < final else m
        if period["rain_through"] != (boundary if month < final else through).isoformat():
            raise ValueError("Fin de période des précipitations incohérente.")
        periods.append(period)

    latest = max(stamps) if all(stamps) else None
    outcome = dict(available=latest, features=None, rain_coverage_pct=None, reason=None)
    end = date(year, final, monthrange(year, final)[1])
    if not dated.known(latest, end, cutoff):
        return outcome | dict(reason="Édition météo indisponible à cette date.")
    total = spring_weather._season(periods, expected=expected)
    outcome["rain_coverage_pct"] = total["rain_coverage_pct"]
    if total["rain_mm"] is None:
        return outcome | dict(reason="Relevés de pluie incomplets.")
    if total["temp_c"] is None:
        return outcome | dict(reason="Relevés de température insuffisants.")
    x = {k: total[k] for k in spring.WEATHER}
    x["temp_c"] = months[-1]["temp_c"]
    if not all(isfinite(v) for v in x.values()):
        raise ValueError("Relevé météo non fini.")
    return outcome | dict(features=x)


def replay(
    sites: list[Data], weather: dict[str, Data], snapshot: harvest.Snapshot, versions: Data
) -> tuple[list[Data], list[Data]]:
    """Issue at all four horizons before joining any of the held-out outcomes."""
    stations = {s["code"]: s["station"] for s in sites}
    if (
        set(stations) != harvest.DEPARTMENTS
        or len(stations) != len(sites)
        or any(fields.REGIONS[s["code"]] != s["region"] for s in sites)
    ):
        raise ValueError("Réseau météo incomplet, dupliqué ou hors région.")
    # Reuse the phase 36 fit order so July is reproducible bit for bit.
    order = [*SITES, *sorted(set(stations) - SITES.keys())]
    records = {(r.department, r.year): r for r in snapshot.records if r.crop == "wine"}
    rows: list[Data] = []
    folds = []
    for year in coverage.YEARS:
        prior = range(coverage.START, year - 1)
        for horizon in HORIZONS:
            cutoff = date(year, horizon, 1)
            readings = {
                (station, y): project(weather, station, y, cutoff)
                for station in set(stations.values())
                for y in [*prior, year]
            }
            history = []
            tests: dict[str, Data] = {}
            for code in order:
                station = stations[code]
                for y in prior:
                    climate = readings[station, y]
                    if climate["reason"] or (code, y) not in records:
                        continue
                    target = dated.label(records[code, y], records, versions, cutoff)
                    if target is not None:
                        history.append(
                            dict(
                                department=code,
                                year=y,
                                station=station,
                                x=climate["features"],
                                y=target["actual"],
                                available=max(climate["available"], target["available"]),
                            )
                        )
                area = coverage._vineyard(code, cutoff, records, versions)
                current = (
                    readings[station, year]
                    | area
                    | dict(
                        department=code,
                        year=year,
                        station=station,
                        horizon=horizon,
                        as_of=cutoff.isoformat(),
                        probabilities=None,
                        train_n=0,
                        last_year=None,
                    )
                )
                if area["area_ha"] is None:
                    current["reason"] = "Aucune surface viticole positive documentée de N−6 à N−2."
                rows.append(current)
                if current["reason"] is None:
                    tests[code] = current
            for region, codes in backtest.REGIONS.items():
                batch = [tests[code] for code in codes if code in tests]
                if not batch:
                    continue
                samples = [
                    dict(
                        department=r["department"],
                        year=year,
                        station=r["station"],
                        x=r["features"],
                        available=max(r["available"], r["area_available"]),
                    )
                    for r in batch
                ]
                audit = local_climate._fit(
                    region, cutoff, history, batch, methods=METHODS, samples=samples
                )
                folds.append(audit | dict(horizon=horizon))

    for r in rows:
        record = records.get((r["department"], r["year"]))
        result = dated.label(record, records, versions, None) if record is not None else None
        r.update(
            actual=result["actual"] if result else None,
            change_pct=result["change_pct"] if result else None,
        )
    return rows, folds


def fixed_training(folds: list[Data]) -> list[Data]:
    """Sensitivity analysis on shared historical cases, preserving each issue's test pool.

    Intersect only training identifiers within a prediction year and held-out region.
    Each horizon retains its own feature values and version checks. Never use a later
    test pool or a harvest outcome to decide which predictions to make.
    """
    cohorts: dict[tuple[int, str], dict[int, set[dated.Key]]] = {}
    for fold in folds:
        cutoff = date.fromisoformat(fold["as_of"])
        season = cohorts.setdefault((cutoff.year, fold["region"]), {})
        horizon = fold["horizon"]
        if horizon not in HORIZONS or horizon in season or cutoff != date(cutoff.year, horizon, 1):
            raise ValueError("Échéance d’apprentissage dupliquée ou invalide.")
        keys = {(r["department"], r["year"]) for r in fold["train"]}
        if len(keys) != len(fold["train"]):
            raise ValueError("Exemple d’apprentissage dupliqué.")
        season[horizon] = keys
    shared = {
        group: set.intersection(*season.values())
        for group, season in cohorts.items()
        if len(season) == len(HORIZONS)
    }
    result = []
    for fold in folds:
        cutoff = date.fromisoformat(fold["as_of"])
        ids = shared.get((cutoff.year, fold["region"]))
        if ids is None:
            continue
        train = [r for r in fold["train"] if (r["department"], r["year"]) in ids]
        tests = [dict(r) for r in fold["test"]]
        batch = [
            dict(department=r["department"], year=r["year"], probabilities=None) for r in tests
        ]
        audit = local_climate._fit(
            fold["region"], cutoff, train, batch, methods=METHODS, samples=tests
        )
        for sample, prediction in zip(tests, batch, strict=True):
            sample["probabilities"] = prediction["probabilities"]
        result.append(audit | dict(horizon=cutoff.month))
    return result
