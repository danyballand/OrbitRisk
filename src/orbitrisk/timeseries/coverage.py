"""Measure the separate effects of more years and more sites on July wine forecasts."""

from collections import defaultdict
from datetime import date
from math import fsum, isfinite
from statistics import mean
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.catalog.parcel_sites import SITES
from orbitrisk.timeseries import backtest, dated, fields, phenology_models, spring

Data = dict[str, Any]
YEARS = tuple(range(2021, 2026))
START = 2014
# Training roster, first year. Predictions are issued for the entire held-out region.
SCENARIOS = {
    "pilot": (True, 2018),
    "history": (True, START),
    "wide": (False, 2018),
    "full": (False, START),
    "isolated": (False, START),
}
SCOPES = ("national", "pilot", "satellite")
MIN_AREA = 1000


def _weather(raw: Data, station: str, year: int, cutoff: date) -> Data:
    """Check all editions including the next month's 00 UTC rain report."""
    months = raw["months"]
    if (
        year > cutoff.year
        or raw["year"] != year
        or raw["station"] != station
        or [(m["year"], m["month"]) for m in months] != [(year, m) for m in spring.MONTHS]
    ):
        raise ValueError("Station ou période de printemps incohérente.")
    stamps = [raw["available"], raw["station_available"]]
    for m in months:
        stamps.append(m["available"])
        required = [m["month"]] + ([m["month"] + 1] if m["month"] < 5 else [])
        if [s["observed_through"][:7] for s in m["sources"]] != [
            f"{year}-{n:02d}" for n in required
        ]:
            raise ValueError("Sources météo manquantes ou incompatibles.")
        for source in m["sources"]:
            stamp = source["available"]
            if stamp and stamp < source["observed_through"][:10]:
                raise ValueError("Édition météo antérieure à sa mesure.")
            stamps.extend((stamp, source["modified"][:10] if source["modified"] else None))
    latest = max(stamps) if all(stamps) else None
    visible = dated.known(latest, date(year, 5, 31), cutoff)
    x: Data = {k: raw[k] if visible else None for k in (*spring.WEATHER[1:], "rain_coverage_pct")}
    x["temp_c"] = months[-1]["temp_c"] if visible else None
    if not visible:
        reason = "Édition météo indisponible à cette date."
    elif x["rain_mm"] is None:
        reason = "Relevés de pluie incomplets."
    elif any(x[k] is None for k in spring.WEATHER):
        reason = "Relevés de température insuffisants."
    elif not all(isfinite(x[k]) for k in spring.WEATHER):
        raise ValueError("Relevé de printemps non fini.")
    else:
        reason = None
    return x | dict(available=latest, reason=reason)


def _vineyard(
    code: str, cutoff: date, records: dict[dated.Key, harvest.Observation], versions: Data
) -> Data:
    """Require a previously documented positive vineyard area, without seeing the test yield."""
    for y in range(cutoff.year - 2, cutoff.year - 7, -1):
        row = records.get((code, y))
        if not row:
            continue
        stamp = versions.get(row.source, {}).get("available")
        if dated.known(stamp, date(y, 1, 1), cutoff) and row.area:
            return dict(area_ha=row.area, area_year=y, area_available=stamp)
    return dict(area_ha=None, area_year=None, area_available=None)


def _fit(
    name: str, cutoff: date, region: str, excluded: set[str], history: list[Data], tests: list[Data]
) -> Data:
    pilot, start = SCENARIOS[name]
    train = [
        r
        for r in history
        if fields.REGIONS[r["department"]] != region
        and r["year"] >= start
        and (not pilot or r["department"] in SITES)
        and (name != "isolated" or r["station"] not in excluded)
    ]
    if any(r["year"] > cutoff.year - 2 or r["available"] >= cutoff.isoformat() for r in train):
        raise ValueError("Échéance d’apprentissage invalide.")
    years = sorted({r["year"] for r in train})
    stations = {r["station"] for r in train}
    audit: Data = dict(
        scenario=name,
        as_of=cutoff.isoformat(),
        region=region,
        train=[r["id"] for r in train],
        test=[r["department"] for r in tests],
        train_years=years,
        station_n=len(stations),
        shared_stations=sorted(stations & excluded),
        train_n=len(train),
        last_year=max(years, default=None),
        frequency=None,
        model=None,
        reason=None,
    )
    if len(train) < dated.MIN_TRAIN or len(years) < 2 or len({r["y"] for r in train}) < 2:
        audit["reason"] = "Historique hors région insuffisant à cette date."
    elif tests:
        values, audit["model"] = phenology_models._predict(spring.WEATHER, train, tests)
        audit["frequency"] = mean(r["y"] for r in train)
        for test, p in zip(tests, values, strict=True):
            test["forecasts"][name] = dict(probability=p)
    for test in tests:
        result = test["forecasts"].setdefault(name, dict(probability=None))
        result.update({k: audit[k] for k in ("train_n", "last_year", "frequency", "reason")})
    return audit


def _prior(edition: Data) -> dict[dated.Key, Data]:
    """Reuse only predictions from the frozen satellite experiment, never the final labels."""
    return {
        (s["code"], r["year"]): dict(
            as_of=r["as_of"],
            station=r["station"],
            trajectory=(r["forecasts"]["satellite"]["probabilities"] or {}).get("trajectory"),
        )
        for s in edition["sites"]
        for r in s["seasons"]
    }


def probabilities(row: Data) -> Data:
    p = {k: f["probability"] for k, f in row["forecasts"].items()}
    p.update(
        frequency=row["forecasts"]["full"]["frequency"],
        trajectory=row["trajectory"],
        blend=row["blend"],
    )
    return p


def scores(rows: list[Data], scope: str, *, sensitivity: bool = False) -> Data:
    cohort = [
        r
        for r in rows
        if scope == "national" or (r["department"] in SITES and r["year"] in spring.YEARS)
    ]
    names = ["frequency", *SCENARIOS]
    if scope == "satellite":
        names.extend(["trajectory", "blend"])
    pairs = ((r, probabilities(r)) for r in cohort)
    paired = [(r, p) for r, p in pairs if all(p[k] is not None for k in names)]
    tests = [(r, p) for r, p in paired if r["actual"] is not None]
    positives = sum(r["actual"] for r, _ in tests)
    # Several departments share a single station. Also average errors within
    # each station and season before assigning those groups equal weight.
    groups: dict[tuple[str, int], list[int]] = defaultdict(list)
    for i, (r, _) in enumerate(tests):
        groups[r["station"], r["year"]].append(i)
    methods: Data = {}
    for name in names:
        if any(not 0 <= p[name] <= 1 for _, p in paired):
            raise ValueError("Probabilité hors limites.")
        errors = [(p[name] - r["actual"]) ** 2 for r, p in tests]
        brier = fsum(errors) / len(errors) if errors else None
        alerts = [r for r, p in tests if p[name] >= 0.5]
        tp = sum(r["actual"] for r in alerts)
        methods[name] = dict(
            brier=brier,
            station_brier=mean(mean(errors[i] for i in ids) for ids in groups.values())
            if groups
            else None,
            tp_station_years=len({(r["station"], r["year"]) for r in alerts if r["actual"]}),
            unverified_alerts=sum(r["actual"] is None and p[name] >= 0.5 for r, p in paired),
            tp=tp,
            fp=len(alerts) - tp,
            fn=positives - tp,
            gain_vs_frequency=None
            if not tests
            else (0.0 if name == "frequency" else methods["frequency"]["brier"] - brier),
            gain_range=None,
        )
    if sensitivity:
        years = {r["year"] for r, _ in tests}
        if len(years) > 1:
            omitted = [
                scores([r for r, _ in tests if r["year"] != y], scope) for y in sorted(years)
            ]
            for name, m in methods.items():
                gains = [s["methods"][name]["gain_vs_frequency"] for s in omitted]
                m["gain_range"] = [min(gains), max(gains)]
    return dict(
        total=len(cohort),
        predicted=len(paired),
        n=len(tests),
        positives=positives,
        station_years=len(groups),
        methods=methods,
    )


def replay(
    sites: list[Data],
    weather: dict[str, Data],
    snapshot: harvest.Snapshot,
    versions: Data,
    previous: Data,
) -> tuple[Data, list[Data], dict[str, Data]]:
    records = {(r.department, r.year): r for r in snapshot.records if r.crop == "wine"}
    prior = _prior(previous)
    by_code: dict[str, Data] = {s["code"]: s | dict(seasons=[]) for s in sites}
    if (
        set(by_code) != harvest.DEPARTMENTS
        or len(by_code) != len(sites)
        or any(
            s["region"] != fields.REGIONS[c] or s["pilot"] != (c in SITES)
            for c, s in by_code.items()
        )
    ):
        raise ValueError("Sites manquants, dupliqués ou hors région.")
    # Reproduce the training order of the original 30 sites, then append new sites.
    order = [*SITES, *sorted(set(by_code) - SITES.keys())]
    audit = []
    library: dict[str, Data] = {}
    for year in YEARS:
        cutoff = date(year, 7, 1)
        latest = year - 2
        readings = {
            (station, y): _weather(weather[f"{station}-{y}"], station, y, cutoff)
            for station in {s["station"] for s in sites}
            for y in [*range(START, latest + 1), year]
        }
        history = []
        for code in order:
            site = by_code[code]
            station = site["station"]
            for y in range(START, latest + 1):
                obs = readings[station, y]
                if obs["reason"] or (code, y) not in records:
                    continue
                target = dated.label(records[code, y], records, versions, cutoff)
                if target is None:
                    continue
                row = dict(
                    id=f"{code}-{y}",
                    department=code,
                    year=y,
                    station=station,
                    available=max(target["available"], obs["available"]),
                    y=target["actual"],
                    x={k: obs[k] for k in spring.WEATHER},
                )
                if library.setdefault(row["id"], row) != row:
                    raise ValueError("Édition d’apprentissage incohérente.")
                history.append(row)
            area = _vineyard(code, cutoff, records, versions)
            current: Data = (
                readings[station, year]
                | area
                | dict(
                    year=year,
                    department=code,
                    station=station,
                    as_of=cutoff.isoformat(),
                    forecasts={},
                    trajectory=None,
                    blend=None,
                )
            )
            if area["area_ha"] is None:
                current["reason"] = "Aucune surface viticole positive documentée de N−6 à N−2."
            if current["reason"]:
                current["forecasts"] = {
                    name: dict(
                        probability=None,
                        frequency=None,
                        reason=current["reason"],
                        train_n=0,
                        last_year=None,
                    )
                    for name in SCENARIOS
                }
            site["seasons"].append(current)

        for region, codes in backtest.REGIONS.items():
            excluded = {by_code[c]["station"] for c in codes}
            tests = []
            for code in codes:
                current = by_code[code]["seasons"][-1]
                if not current["reason"]:
                    tests.append(
                        dict(
                            department=code,
                            x={k: current[k] for k in spring.WEATHER},
                            forecasts=current["forecasts"],
                        )
                    )
            if not tests:
                continue
            for name in SCENARIOS:
                audit.append(_fit(name, cutoff, region, excluded, history, tests))

        for code in SITES:
            if year not in spring.YEARS:
                continue
            current = by_code[code]["seasons"][-1]
            old = prior[code, year]
            if old["as_of"] != current["as_of"] or old["station"] != by_code[code]["station"]:
                raise ValueError("Échéance ou station modifiée pour le site pilote.")
            if current["reason"]:
                continue
            full = current["forecasts"]["full"]["probability"]
            current["trajectory"] = old["trajectory"]
            if full is not None and old["trajectory"] is not None:
                current["blend"] = (full + old["trajectory"]) / 2

    # Final yields enter only here, after the last forecast of every scenario.
    rows = []
    for code, site in by_code.items():
        for r in site["seasons"]:
            observed = records.get((code, r["year"]))
            outcome = dated.label(observed, records, versions, None) if observed else None
            r.update(
                actual=outcome["actual"] if outcome else None,
                change_pct=outcome["change_pct"] if outcome else None,
            )
            rows.append(r)

    report = dict(
        sites=list(by_code.values()),
        summary={k: scores(rows, k, sensitivity=True) for k in SCOPES},
        annual={
            str(y): {k: scores([r for r in rows if r["year"] == y], k) for k in SCOPES}
            for y in YEARS
        },
        regions={
            reg: scores([r for r in rows if r["department"] in codes], "national")
            for reg, codes in backtest.REGIONS.items()
        },
        subsets={
            "new": scores(
                [r for r in rows if r["department"] not in SITES], "national", sensitivity=True
            ),
            "large": scores(
                [r for r in rows if (r["area_ha"] or 0) >= MIN_AREA], "national", sensitivity=True
            ),
        },
    )
    return report, audit, library
