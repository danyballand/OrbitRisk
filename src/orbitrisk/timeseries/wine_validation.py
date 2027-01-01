"""Join final yields to frozen forecasts and separate annual from spatial error."""

from collections import defaultdict
from datetime import date
from math import fsum, isclose
from statistics import fmean
from typing import Any

from orbitrisk.timeseries import coverage, fields, wine_decisions
from orbitrisk.timeseries.wine_calendar import HORIZONS

Data = dict[str, Any]
MODELS = ("frequency", "raw", "calibrated", "network", "blended")


def _issue(site: Data, year: int, issue: Data, row: Data | None) -> Data:
    h = issue["horizon"]
    stamp = date(year, h, 1).isoformat()
    raw = issue["weather"]
    scores = raw["probabilities"]
    if issue["as_of"] != stamp or (scores is None) != (row is None):
        raise ValueError("Émission ou abstention différente de la prévision d’origine.")
    if row is None:
        if not raw["reason"]:
            raise ValueError("Abstention météo sans motif.")
        return dict(
            as_of=stamp,
            horizon=h,
            reason=raw["reason"],
            history_n=0,
            history_years=[],
            history_available=None,
            network_n=0,
            weight=None,
            offset=None,
            **dict.fromkeys(MODELS),
        )
    if (
        row["region"] != site["region"]
        or row["as_of"] != stamp
        or any(
            not isclose(row[m], scores[k], abs_tol=1e-12, rel_tol=0)
            for m, k in (("frequency", "frequency"), ("raw", "logit"))
        )
    ):
        raise ValueError("Prévision météo initiale non reproduite.")
    years = row["history_years"]
    latest = row["history_available"]
    if (
        years != sorted(set(years))
        or any(y not in coverage.YEARS or y > year - 2 for y in years)
        or bool(row["history_n"]) != bool(years)
        or bool(latest) != bool(years)
        or (latest and date.fromisoformat(latest) >= date.fromisoformat(stamp))
    ):
        raise ValueError("Historique indisponible à cette date.")
    if row["calibrated"] is None:
        if not row["reason"] or any(
            row[k] is not None for k in ("offset", "network", "weight", "blended")
        ):
            raise ValueError("Correction partielle ou abstention inexpliquée.")
    elif (
        row["reason"] is not None
        or row["history_n"] < 30
        or len(years) < 2
        or row["network_n"] < 1
        or row["offset"] is None
        or any(row[k] is None or not 0 <= row[k] <= 1 for k in (*MODELS, "weight"))
        or not isclose(
            row["blended"],
            row["network"] + row["weight"] * (row["calibrated"] - row["network"]),
            abs_tol=1e-12,
            rel_tol=0,
        )
    ):
        raise ValueError("Mélange local ou historique de correction invalide.")
    return {k: v for k, v in row.items() if k not in {"department", "region", "year"}}


def align(source: Data, predictions: list[Data]) -> list[Data]:
    """The actual harvest never enters training, calibration or the contemporary network."""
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
        for season in site["seasons"]:
            year = season["year"]
            if [i["horizon"] for i in season["issues"]] != list(HORIZONS) or season[
                "actual"
            ] not in (0, 1, None):
                raise ValueError("Échéances ou résultat de contrôle incomplets.")
            issues = [
                _issue(site, year, i, index.pop((code, year, i["horizon"]), None))
                for i in season["issues"]
            ]
            seasons.append(season | dict(issues=issues))
        sites.append(site | dict(seasons=seasons))
    if index or len(sites) != len({s["code"] for s in sites}):
        raise ValueError("Département dupliqué ou prévision sans site.")
    return sites


def rows(sites: list[Data]) -> list[Data]:
    return [
        dict(
            department=s["code"],
            name=s["name"],
            station=s["station"],
            region=s["region"],
            year=r["year"],
            actual=r["actual"],
            change_pct=r["change_pct"],
            **i,
        )
        for s in sites
        for r in s["seasons"]
        for i in r["issues"]
    ]


def _metrics(cases: list[Data], method: str) -> Data:
    # Centre prediction errors separately for each year. This identity does
    # not assume that stations, or harvests within a year, are independent.
    years: dict[int, list[float]] = defaultdict(list)
    stations: dict[tuple[str, int], list[float]] = defaultdict(list)
    bins: list[list[Data]] = [[] for _ in range(5)]
    for row in cases:
        error = row[method] - row["actual"]
        years[row["year"]].append(error)
        stations[row["station"], row["year"]].append(error**2)
        bins[min(4, int(row[method] * 5))].append(row)
    n = len(cases)
    means = {year: fmean(errors) for year, errors in years.items()}
    level = fsum(len(errors) * means[y] ** 2 for y, errors in years.items())
    local = fsum((err - means[y]) ** 2 for y, errors in years.items() for err in errors)
    return dict(
        mean_probability=fmean(r[method] for r in cases) if n else None,
        bias=fmean(r[method] - r["actual"] for r in cases) if n else None,
        brier=fmean((r[method] - r["actual"]) ** 2 for r in cases) if n else None,
        level_error=level / n if n else None,
        local_error=local / n if n else None,
        station_brier=fmean(fmean(v) for v in stations.values()) if n else None,
        within_year_auc=wine_decisions.within_year_auc(cases, method),
        tp_50=sum(r[method] >= 0.5 and r["actual"] == 1 for r in cases) if n else None,
        fp_50=sum(r[method] >= 0.5 and r["actual"] == 0 for r in cases) if n else None,
        bins=[
            dict(
                low=j / 5,
                high=(j + 1) / 5,
                n=len(group),
                mean_probability=fmean(r[method] for r in group) if group else None,
                observed=fmean(r["actual"] for r in group) if group else None,
            )
            for j, group in enumerate(bins)
        ],
    )


def evaluate(sample: list[Data], horizon: int) -> Data:
    """Compare every method on identical rows. Count missing labels separately."""
    pool = [r for r in sample if r["horizon"] == horizon]
    predicted = [r for r in pool if r["calibrated"] is not None]
    cases: list[Data] = [
        dict(r, probabilities={m: r[m] for m in MODELS})
        for r in predicted
        if r["actual"] is not None
    ]
    positives = sum(r["actual"] for r in cases)
    return dict(
        horizon=horizon,
        total=len(pool),
        issued=sum(r["raw"] is not None for r in pool),
        predicted=len(predicted),
        n=len(cases),
        positives=positives,
        observed=positives / len(cases) if cases else None,
        station_years=len({(r["station"], r["year"]) for r in cases}),
        methods={m: _metrics(cases, m) for m in MODELS},
    )


def compare(source: Data, predictions: list[Data]) -> Data:
    sites = align(source, predictions)
    all_rows = rows(sites)
    return dict(
        sites=sites,
        summary=[evaluate(all_rows, h) for h in HORIZONS],
        annual={
            str(y): [evaluate([r for r in all_rows if r["year"] == y], h) for h in HORIZONS]
            for y in coverage.YEARS
        },
    )
