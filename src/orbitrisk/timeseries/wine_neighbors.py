"""Score paired vineyard forecasts within a year, at fixed geographic distances."""

from collections import defaultdict
from datetime import date
from itertools import combinations
from math import isfinite
from statistics import fmean
from typing import Any

from pyproj import Geod

from orbitrisk.timeseries import coverage, fields, wine_decisions
from orbitrisk.timeseries.wine_calendar import HORIZONS
from orbitrisk.timeseries.wine_local_models import MODELS

Data = dict[str, Any]
RADIUS_KM = 150
SENSITIVITY_KM = (100, RADIUS_KM, 200)
EPSILON = 1e-12


def neighbors(sites: list[Data], radius: float = RADIUS_KM) -> dict[str, list[Data]]:
    """Freeze the graph before consulting forecasts, outcomes or vineyard area."""
    geod = Geod(ellps="WGS84")
    graph: dict[str, list[Data]] = {s["code"]: [] for s in sites}
    if len(graph) != len(sites) or not isfinite(radius) or radius <= 0:
        raise ValueError("Département dupliqué ou rayon incorrect.")
    for a, b in combinations(sites, 2):
        km = geod.inv(a["lon"], a["lat"], b["lon"], b["lat"])[2] / 1000
        if not isfinite(km) or km <= 0:
            raise ValueError("Points de référence invalides.")
        if km <= radius:
            common = dict(km=km, same_station=a["station"] == b["station"])
            graph[a["code"]].append(common | dict(code=b["code"]))
            graph[b["code"]].append(common | dict(code=a["code"]))
    for nearby in graph.values():
        nearby.sort(key=lambda r: (r["km"], r["code"]))
    return graph


def _issue(site: Data, year: int, original: Data, row: Data | None) -> Data:
    h = original["horizon"]
    stamp = date(year, h, 1).isoformat()
    raw = original["weather"]
    if original["as_of"] != stamp or (raw["probabilities"] is None) != (row is None):
        raise ValueError("Émission ou abstention météo incompatible.")
    if row is None:
        if not raw["reason"]:
            raise ValueError("Abstention météo sans motif.")
        return dict(
            as_of=stamp,
            horizon=h,
            available=None,
            years=[],
            ndvi_years=[],
            frost_dates=[],
            x={},
            **{
                panel: dict(train_n=0, last_year=None, probabilities=None, reason=raw["reason"])
                for panel in MODELS
            },
        )
    if (
        row["station"] != site["station"]
        or row["region"] != site["region"]
        or row["as_of"] != stamp
        or date.fromisoformat(row["available"]) >= date(year, h, 1)
        or any(row["x"].get(k) != v for k, v in raw["x"].items())
        or any(
            ys != sorted(set(ys)) or any(not year - 5 <= y < year for y in ys)
            for ys in (row["years"], row["ndvi_years"])
        )
        or len(row["frost_dates"]) != raw["x"]["frost_days"]
        or any(
            not date(year, 3, 1) <= date.fromisoformat(d) < date(year, h - 1, 1)
            for d in row["frost_dates"]
        )
    ):
        raise ValueError("Station, période ou relevé incompatible avec la prévision initiale.")
    for panel, models in MODELS.items():
        fit = row[panel]
        scores = fit["probabilities"]
        if scores is None:
            if not fit["reason"]:
                raise ValueError("Abstention sans motif.")
        elif (
            fit["reason"] is not None
            or set(scores) != set(models)
            or any(not 0 <= p <= 1 for p in scores.values())
            or fit["train_n"] < 10
            or not fit["last_year"] <= year - 2
            or len(row["years"]) < 3
            or (panel == "extended" and len(row["ndvi_years"]) < 3)
        ):
            raise ValueError("Prévisions non appariées ou historique insuffisant.")
    return {k: v for k, v in row.items() if k not in {"department", "year", "region", "station"}}


def align(source: Data, predictions: list[Data]) -> list[Data]:
    """Only now attach the observed yield changes to the previously issued forecasts."""
    graph = neighbors(source["sites"])
    index = {(r["department"], r["year"], r["horizon"]): r for r in predictions}
    if len(index) != len(predictions):
        raise ValueError("Prévision dupliquée.")
    sites = []
    for site in source["sites"]:
        code = site["code"]
        if fields.REGIONS[code] != site["region"] or [r["year"] for r in site["seasons"]] != list(
            coverage.YEARS
        ):
            raise ValueError("Région ou campagne incompatible.")
        seasons = []
        for r in site["seasons"]:
            year = r["year"]
            if [i["horizon"] for i in r["issues"]] != list(HORIZONS) or r["actual"] not in (
                0,
                1,
                None,
            ):
                raise ValueError("Échéances ou résultat de contrôle incomplets.")
            issues = [
                _issue(site, year, i, index.pop((code, year, i["horizon"]), None))
                for i in r["issues"]
            ]
            seasons.append(r | dict(issues=issues))
        sites.append(site | dict(neighbors=graph[code], seasons=seasons))
    if index:
        raise ValueError("Prévision sans site.")
    return sites


def rows(sites: list[Data], panel: str) -> list[Data]:
    return [
        dict(
            department=s["code"],
            region=s["region"],
            station=s["station"],
            year=r["year"],
            actual=r["actual"],
            change_pct=r["change_pct"],
            panel=panel,
            **{k: v for k, v in i.items() if k not in MODELS},
            **i[panel],
        )
        for s in sites
        for r in s["seasons"]
        for i in r["issues"]
    ]


def _pair(a: Data, b: Data, edge: Data) -> Data:
    # Only verified pairs with discordant outcomes support a ranking.
    reason = None
    if a["probabilities"] is None or b["probabilities"] is None:
        reason = "missing"
    elif a["actual"] is None or b["actual"] is None:
        reason = "unknown"
    elif edge["same_station"]:
        reason = "same_station" if a["actual"] != b["actual"] else "same_station_and_outcome"
    elif a["actual"] == b["actual"]:
        reason = "same_outcome"
    results = {}
    if reason is None:
        for method, p in a["probabilities"].items():
            margin = (p - b["probabilities"][method]) * (a["actual"] - b["actual"])
            results[method] = 0.5 if abs(margin) <= EPSILON else float(margin > 0)
    return dict(
        department_a=a["department"],
        department_b=b["department"],
        year=a["year"],
        horizon=a["horizon"],
        panel=a["panel"],
        km=edge["km"],
        station_a=a["station"],
        station_b=b["station"],
        same_station=edge["same_station"],
        same_region=a["region"] == b["region"],
        actual_a=a["actual"],
        actual_b=b["actual"],
        reason=reason,
        results=results,
    )


def pairs(sample: list[Data], graph: dict[str, list[Data]]) -> list[Data]:
    """Generate unordered pairs within one panel and date only."""
    index = {(r["department"], r["year"], r["horizon"], r["panel"]): r for r in sample}
    if len(index) != len(sample):
        raise ValueError("Cas géographique dupliqué.")
    return [
        _pair(a, b, edge)
        for a in sample
        for edge in graph[a["department"]]
        if a["department"] < edge["code"]
        and (b := index.get((edge["code"], a["year"], a["horizon"], a["panel"]))) is not None
    ]


def _rank(paired: list[Data], model: str) -> Data:
    scores = [r["results"][model] for r in paired]
    gain = fmean(r["results"][model] - r["results"]["raw"] for r in paired) if paired else None
    return dict(
        wins=scores.count(1),
        losses=scores.count(0),
        ties=scores.count(0.5),
        near_auc=fmean(scores) if scores else None,
        gain_vs_raw=gain,
    )


def evaluate(sample: list[Data], links: list[Data], panel: str, horizon: int) -> Data:
    """One vote per eligible pair. Never turn unverified cases into controls."""
    cohort = [r for r in sample if r["horizon"] == horizon and r["panel"] == panel]
    predicted = [r for r in cohort if r["probabilities"] is not None]
    cases = [r for r in predicted if r["actual"] is not None]
    candidates = [
        r for r in links if r["horizon"] == horizon and r["panel"] == panel and r["km"] <= RADIUS_KM
    ]
    matched = [r for r in candidates if r["reason"] is None]
    station_groups: dict[tuple[int, str, str], list[Data]] = defaultdict(list)
    years: dict[int, list[Data]] = defaultdict(list)
    for r in matched:
        x, y = sorted([r["station_a"], r["station_b"]])
        station_groups[r["year"], x, y].append(r)
        years[r["year"]].append(r)
    methods = {}
    for m in MODELS[panel]:
        methods[m] = _rank(matched, m) | dict(
            brier=fmean((r["probabilities"][m] - r["actual"]) ** 2 for r in cases)
            if cases
            else None,
            mean_probability=fmean(r["probabilities"][m] for r in cases) if cases else None,
            within_year_auc=wine_decisions.within_year_auc(cases, m),
            station_auc=fmean(fmean(r["results"][m] for r in g) for g in station_groups.values())
            if matched
            else None,
            year_auc=fmean(fmean(r["results"][m] for r in g) for g in years.values())
            if matched
            else None,
        )
    return dict(
        horizon=horizon,
        total=len(cohort),
        predicted=len(predicted),
        n=len(cases),
        positives=sum(r["actual"] for r in cases),
        pairs=len(matched),
        station_pairs=len(station_groups),
        departments=len({r[k] for r in matched for k in ("department_a", "department_b")}),
        same_station=sum(r["reason"] == "same_station" for r in candidates),
        same_outcome=sum(r["reason"] == "same_outcome" for r in candidates),
        methods=methods,
    )


def sensitivity(links: list[Data], panel: str) -> list[Data]:
    """Check multiple radii, same-region comparisons and the influence of a single year."""
    result = []
    for h in HORIZONS:
        verified = [r for r in links if r["horizon"] == h and r["reason"] is None]
        for radius in SENSITIVITY_KM:
            nearby = [r for r in verified if r["km"] <= radius]
            groups = {"all": nearby}
            if radius == RADIUS_KM:
                groups["same_region"] = [r for r in nearby if r["same_region"]]
                groups.update(
                    {
                        f"without_{year}": [r for r in nearby if r["year"] != year]
                        for year in coverage.YEARS
                    }
                )
            for scope, group in groups.items():
                for m in MODELS[panel]:
                    result.append(
                        dict(
                            panel=panel,
                            horizon=h,
                            km=radius,
                            scope=scope,
                            model=m,
                            pairs=len(group),
                            **_rank(group, m),
                        )
                    )
    return result


def compare(source: Data, predictions: list[Data]) -> Data:
    sites = align(source, predictions)
    graph = neighbors(sites, max(SENSITIVITY_KM))
    summary = {}
    annual: dict[str, Data] = defaultdict(dict)
    controls = []
    for panel in MODELS:
        sample = rows(sites, panel)
        links = pairs(sample, graph)
        summary[panel] = [evaluate(sample, links, panel, h) for h in HORIZONS]
        controls.extend(sensitivity(links, panel))
        for year in coverage.YEARS:
            vintage = [r for r in sample if r["year"] == year]
            same_year = [r for r in links if r["year"] == year]
            annual[str(year)][panel] = [evaluate(vintage, same_year, panel, h) for h in HORIZONS]
    return dict(sites=sites, summary=summary, annual=annual, sensitivity=controls)
