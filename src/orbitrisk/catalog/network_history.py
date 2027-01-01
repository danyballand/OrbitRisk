"""July wine cohorts on the fixed SYNOP network, including its pre-publication years.

Only the choice of station is retrospective in 2019 and 2020. Do not move the
observation, harvest or vineyard-area cutoffs to the station publication date.
The original dated folds and their eligibility checks stay intact from 2021.
"""

import hashlib
import json
from datetime import UTC, date, datetime
from math import isfinite
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    coverage_weather,
    fields,
    harvest,
    risk_weather,
    spring_weather,
    wine_calendar,
    wine_risks,
)
from orbitrisk.catalog.parcel_sites import SITES
from orbitrisk.timeseries import backtest, coverage, dated, local_climate, spring
from orbitrisk.timeseries import fields as geography
from orbitrisk.timeseries import wine_calendar as calendar
from orbitrisk.timeseries import wine_risks as risks

Data = dict[str, Any]
HORIZON = 7
EARLY = (2018, 2019, 2020)
YEARS = EARLY + coverage.YEARS
STATION_AVAILABLE = coverage_weather.STATION_AVAILABLE
MONTHS = (3, 4, 5)


def _editions(year: int) -> list[Data]:
    return [risk_weather.report()["sources"][f"{year}-{m}"] for m in MONTHS]


def _stamp(year: int) -> str:
    return max(
        risk_weather._edition(s, year, m) for m, s in zip(MONTHS, _editions(year), strict=True)
    )


def _project(weather: Data, station: str, year: int, cutoff: date) -> Data:
    """Recover the date of the observations separately from NOAA station metadata."""
    source = weather[f"{station}-{year}"]
    months = source["months"][:3]
    if (
        source["station"] != station
        or source["year"] != year
        or source["station_available"] != STATION_AVAILABLE
        or any(
            m["source"][k] != edition[k]
            for m, edition in zip(months, _editions(year), strict=True)
            for k in ("available", "modified", "observed_through", "sha256", "url")
        )
        or any(
            m["year"] != year or m["available"] != max(STATION_AVAILABLE, m["source"]["available"])
            for m in months
        )
    ):
        raise ValueError("Éditions mensuelles et journalières incompatibles.")
    available = _stamp(year)
    result: Data = dict(available=available, x=None, reason=None)
    if not dated.known(available, date(year, 5, 31), cutoff):
        return result | dict(reason="Édition météo indisponible à cette date.")
    # March and April have a closing observation at midnight in the next archive.
    periods = [m | m["through_midnight"] for m in months[:2]] + [months[2]]
    for m, period in zip(MONTHS, periods, strict=True):
        end = datetime(year, m + 1, 1, tzinfo=UTC)
        if m == MONTHS[-1]:
            end -= spring_weather.STEP
        if period["rain_through"] != end.isoformat():
            raise ValueError("Fin de période des précipitations incohérente.")
    total = spring_weather._season(periods, expected=MONTHS)
    if total["rain_mm"] is None:
        return result | dict(reason="Relevés de pluie incomplets.")
    if total["temp_c"] is None:
        return result | dict(reason="Relevés de température insuffisants.")
    result["x"] = {k: total[k] for k in spring.WEATHER} | dict(temp_c=months[-1]["temp_c"])
    return result


def prepare(
    fold: Data, samples: risks.Lookup, stations: dict[str, str]
) -> tuple[dict[str, list[Data]], dict[str, list[Data]], dict[risks.Trial, Data], set[str]]:
    """Apply the daily completeness filter and exclude every held-out station."""
    cutoff = date.fromisoformat(fold["as_of"])
    if cutoff.month != HORIZON or cutoff.day != 1 or fold["horizon"] != HORIZON:
        raise ValueError("Le bilan requiert une échéance au 1er juillet.")
    if cutoff.year in coverage.YEARS:
        return risks.prepare(fold, samples, stations)
    region = fold["region"]
    years = sorted({r["year"] for r in fold["train"]})
    if (
        cutoff.year not in (2019, 2020)
        or fold.get("station_available") != STATION_AVAILABLE
        or region not in backtest.REGIONS
        or fold["reason"] is not None
        or not fold["test"]
        or len(fold["train"]) < dated.MIN_TRAIN
        or len(years) < 2
        or fold["train_years"] != years
        or fold["last_year"] != years[-1]
        or fold["train_n"] != len(fold["train"])
        or {r["y"] for r in fold["train"]} != {0, 1}
    ):
        raise ValueError("Groupe rétrospectif invalide.")
    excluded = {station for code, station in stations.items() if geography.REGIONS[code] == region}
    accepted: dict[str, list[Data]] = {"train": [], "test": []}
    skipped: dict[str, list[Data]] = {"train": [], "test": []}
    results: dict[risks.Trial, Data] = {}
    seen = set()
    for part in accepted:
        train = part == "train"
        for i, row in enumerate(fold[part]):
            code, year, station = row["department"], row["year"], row["station"]
            if (
                stations.get(code) != station
                or (geography.REGIONS[code] == region) == train
                or (code, year) in seen
                or type(year) is not int
                or (
                    train
                    and (not coverage.START <= year <= cutoff.year - 2 or type(row["y"]) is not int)
                )
                or (not train and (year != cutoff.year or "y" in row or "actual" in row))
                or row["x"].keys() != set(spring.WEATHER)
                or not all(type(x) in (float, int) and isfinite(x) for x in row["x"].values())
                or row["x"]["rain_mm"] < 0
                or row["x"]["frost_days"] < 0
                or not 0 <= row["x"]["hot_spell"] <= row["x"]["hot_days"]
            ):
                raise ValueError("Campagne, région ou données d’apprentissage incompatibles.")
            seen.add((code, year))
            sample = samples[station, year, HORIZON]
            stamp = _stamp(year)
            if (
                sample["available"] != max(STATION_AVAILABLE, stamp)
                or not dated.known(row.get("available"), date(year, 5, 31), cutoff)
                or row["available"] < stamp
            ):
                raise ValueError("Édition incompatible avec l’échéance rétrospective.")
            reason = sample["reason"]
            if train and station in excluded:
                reason = "Station partagée avec la région testée."
            if not train:
                results[code, year, HORIZON] = dict(
                    reason=reason, available=row["available"], probabilities=None, effects=None
                )
            if reason:
                skipped[part].append(dict(index=i, reason=reason))
                continue
            x = {"raw_" + k: v for k, v in row["x"].items()} | sample["observed"]["x"]
            accepted[part].append(dict(row, index=i, x=x))
    return accepted, skipped, results, excluded


def _early(
    year: int,
    stations: dict[str, str],
    weather: Data,
    records: dict[dated.Key, harvest.Observation],
    versions: Data,
    samples: risks.Lookup,
) -> tuple[list[Data], dict[str, Data]]:
    cutoff = date(year, HORIZON, 1)
    prior = range(coverage.START, year - 1)
    readings = {
        (station, y): _project(weather, station, y, cutoff)
        for station in set(stations.values())
        for y in [*prior, year]
    }
    history = []
    tests: dict[str, Data] = {}
    issues = {}
    for code in [*SITES, *sorted(stations.keys() - SITES.keys())]:
        station = stations[code]
        for y in prior:
            climate = readings[station, y]
            if climate["reason"] or (code, y) not in records:
                continue
            target = dated.label(records[code, y], records, versions, cutoff)
            if target:
                history.append(
                    dict(
                        department=code,
                        year=y,
                        station=station,
                        x=climate["x"],
                        y=target["actual"],
                        available=max(climate["available"], target["available"]),
                    )
                )
        area = coverage._vineyard(code, cutoff, records, versions)
        current = readings[station, year]
        sample = samples[station, year, HORIZON]
        reason = current["reason"]
        if not area["area_ha"]:
            reason = "Aucune surface viticole positive documentée de N−6 à N−2."
            if year == 2018:
                reason = "Récoltes et surfaces publiées à partir de 2019."
        if not reason:
            tests[code] = dict(
                department=code,
                year=year,
                station=station,
                x=current["x"],
                available=max(current["available"], area["area_available"]),
            )
        issues[code] = dict(
            as_of=cutoff.isoformat(),
            horizon=HORIZON,
            station_available=STATION_AVAILABLE,
            weather_available=current["available"],
            area_ha=area["area_ha"],
            area_year=area["area_year"],
            reason=reason or sample["reason"],
            temp_pct=sample["temp_pct"],
            rain_pct=sample["rain_pct"],
            observed=sample["observed"],
        )
    folds = []
    for region, codes in backtest.REGIONS.items():
        group = [tests[code] for code in codes if code in tests]
        if group:
            audit = local_climate._fit(
                region,
                cutoff,
                history,
                [r.copy() for r in group],
                methods=calendar.METHODS,
                samples=group,
            )
            folds.append(audit | dict(horizon=HORIZON, station_available=STATION_AVAILABLE))
    return folds, issues


def build() -> tuple[list[Data], Data]:
    """Append the untouched dated calendar to the two earlier retrospective cohorts."""
    ref = wine_risks.report()
    hashes = ref["files"]
    snapshot, digest = harvest.load()
    with ZipFile(wine_calendar.SNAPSHOT) as z, ZipFile(wine_risks.SNAPSHOT) as risks_zip:
        weather, sources, original = [
            json.loads(fields._verified(z, k, hashes[k]))
            for k in ("weather.json", "sources.json", "weather_folds.json")
        ]
        features = json.loads(fields._verified(risks_zip, "features.json", hashes["features.json"]))
    if (
        hashlib.sha256(risk_weather.SNAPSHOT.read_bytes()).hexdigest() != hashes["risk_weather.zip"]
        or digest != sources["harvest_sha256"]
        or ref["calendar_sha256"] != wine_calendar.report()["version"]
    ):
        raise ValueError("Édition de récolte, météo ou calendrier incompatible.")
    records = {(r.department, r.year): r for r in snapshot.records if r.crop == "wine"}
    versions = sources["harvest"]
    stations = {s["code"]: s["station"] for s in ref["sites"]}
    samples = {
        (s, y, HORIZON): features[f"{s}-{y}-{HORIZON}"]
        for s in set(stations.values())
        for y in EARLY
    }
    early = {}
    folds = []
    for y in EARLY:
        extra, early[y] = _early(y, stations, weather, records, versions, samples)
        folds.extend(extra)
    folds.extend(f for f in original if f["horizon"] == HORIZON)
    sites = []
    for site in ref["sites"]:
        code = site["code"]
        seasons = []
        for year, issues in early.items():
            record = records.get((code, year))
            result = dated.label(record, records, versions, None) if record is not None else None
            seasons.append(
                dict(
                    year=year,
                    actual=result["actual"] if result else None,
                    change_pct=result["change_pct"] if result else None,
                    issues=[issues[code]],
                )
            )
        for row in site["seasons"]:
            issue = next(i for i in row["issues"] if i["horizon"] == HORIZON)
            seasons.append(row | dict(issues=[issue | dict(station_available=STATION_AVAILABLE)]))
        sites.append(site | dict(seasons=seasons))
    return folds, dict(
        crop="wine",
        years=list(YEARS),
        horizons=[HORIZON],
        station_available=STATION_AVAILABLE,
        sites=sites,
    )
