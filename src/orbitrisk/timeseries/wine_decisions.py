"""Score frozen, paired wine forecasts. No outcome is used to fit or choose a threshold."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from math import isclose
from statistics import mean
from typing import Any

from orbitrisk.timeseries import coverage, fields, forecast_metrics, wine_models
from orbitrisk.timeseries.wine_calendar import HORIZONS

Data = dict[str, Any]
Key = tuple[str, int, int]
PANELS = ("weather", "satellite")
THRESHOLDS = tuple(range(10, 81, 5))
METHODS = wine_models.METHODS


def _forecast(site: Data, year: int, issue: Data, panel: str, pred: Data | None) -> Data:
    """Check that the experiment reproduces every reference forecast and abstention."""
    old = issue[panel]
    base = {k: old[k] for k in ("reason", "train_n", "last_year")}
    if old["probabilities"] is None:
        if pred is not None or not old["reason"]:
            raise ValueError("Abstention du calendrier non respectée.")
        return base | dict(probabilities=None, x={}, reference={}, effects={})
    if not pred or old["reason"] is not None:
        raise ValueError("Prévision manquante sur un cas admissible.")
    scores = pred["probabilities"]
    method = "weather" if panel == "weather" else "vines"
    if (
        pred["as_of"] != issue["as_of"]
        or pred["year"] != year
        or pred["station"] != site["station"]
        or pred["region"] != site["region"]
        or any(pred[k] != base[k] for k in ("train_n", "last_year"))
        or set(scores) != set(METHODS)
        or any(not 0 <= p <= 1 for p in scores.values())
        or any(
            not isclose(scores[k], old["probabilities"][source], abs_tol=1e-12, rel_tol=0)
            for k, source in (("frequency", "frequency"), ("logit", method))
        )
    ):
        raise ValueError("Écart avec les décisions de référence de la phase 38.")
    groups = wine_models.groups(panel, issue["horizon"])
    if (
        set(pred["reference"]) != set(groups)
        or set(pred["effects"]) != set(METHODS[1:])
        or any(set(g) != set(groups) for g in pred["effects"].values())
    ):
        raise ValueError("Effets ou médianes de groupe incomplets.")
    return base | {k: pred[k] for k in ("probabilities", "reference", "effects", "x")}


def align(source: Data, predictions: dict[str, list[Data]]) -> list[Data]:
    """Join final yields once and only once, after preparing all four models."""
    indexed: dict[str, dict[Key, Data]] = {p: {} for p in PANELS}
    for panel in PANELS:
        for pred in predictions[panel]:
            key = pred["department"], pred["year"], pred["horizon"]
            if key in indexed[panel]:
                raise ValueError("Prévision dupliquée.")
            indexed[panel][key] = pred
    sites: list[Data] = []
    for s in source["sites"]:
        code = s["code"]
        if fields.REGIONS[code] != s["region"] or [r["year"] for r in s["seasons"]] != list(
            coverage.YEARS
        ):
            raise ValueError("Région ou campagne incompatible.")
        seasons = []
        for r in s["seasons"]:
            year = r["year"]
            if [i["horizon"] for i in r["issues"]] != list(HORIZONS) or r["actual"] not in (
                0,
                1,
                None,
            ):
                raise ValueError("Échéances ou résultat de contrôle incomplets.")
            issues = []
            for i in r["issues"]:
                h = i["horizon"]
                if i["as_of"] != date(year, h, 1).isoformat():
                    raise ValueError("Date d’émission incompatible.")
                values = {
                    p: _forecast(s, year, i, p, indexed[p].pop((code, year, h), None))
                    for p in PANELS
                }
                issues.append(dict(horizon=h, as_of=i["as_of"], **values))
            seasons.append(
                dict(year=year, actual=r["actual"], change_pct=r["change_pct"], issues=issues)
            )
        sites.append(s | dict(seasons=seasons))
    if any(indexed.values()) or len(sites) != len({s["code"] for s in sites}):
        raise ValueError("Prévision sans site ou site dupliqué.")
    return sites


def _curve(values: list[float], actual: list[int], unverified: list[float]) -> list[Data]:
    rows = []
    positives = sum(actual)
    for t in THRESHOLDS:
        cutoff = t / 100
        tp = sum(y for p, y in zip(values, actual, strict=True) if p >= cutoff)
        fp = sum(p >= cutoff for p in values) - tp
        rows.append(
            dict(
                threshold=t,
                tp=tp,
                fp=fp,
                fn=positives - tp,
                tn=len(values) - positives - fp,
                unverified_alerts=sum(p >= cutoff for p in unverified),
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / positives if positives else None,
            )
        )
    return rows


def within_year_auc(rows: list[Data], method: str) -> float | None:
    """Compare only pairs from the same harvest year, weighting each pair equally."""
    wins = 0.0
    pairs = 0
    for year in sorted({r["year"] for r in rows}):
        sample = [r for r in rows if r["year"] == year]
        actual = [r["actual"] for r in sample]
        n = sum(actual) * (len(sample) - sum(actual))
        if n:
            scores = [r["probabilities"][method] for r in sample]
            auc = forecast_metrics.score("drop_10", actual, scores)["auc"]
            assert auc is not None
            pairs += n
            wins += auc * n
    return wins / pairs if pairs else None


def _evidence(rows: list[Data], method: str, brier: float) -> Data:
    """Report signed Brier improvement and variability across test campaigns."""
    losses = []
    per_station: dict[tuple[str, int], list[float]] = defaultdict(list)
    for row in rows:
        err = (row["probabilities"][method] - row["actual"]) ** 2
        losses.append(err)
        per_station[row["station"], row["year"]].append(err)
    groups = rows[0]["effects"].get(method, {})
    importance = {}
    for group in groups:
        effects = [r["effects"][method][group] for r in rows]
        substituted = [r["probabilities"][method] - d for r, d in zip(rows, effects, strict=True)]
        if any(not -1e-12 <= p <= 1 + 1e-12 for p in substituted):
            raise ValueError("Probabilité après substitution impossible.")
        gains = [
            (p - r["actual"]) ** 2 - loss
            for p, r, loss in zip(substituted, rows, losses, strict=True)
        ]
        years = sorted({r["year"] for r in rows})
        omitted = (
            [
                mean(g for r, g in zip(rows, gains, strict=True) if r["year"] != year)
                for year in years
            ]
            if len(years) > 1
            else []
        )
        importance[group] = dict(
            mean_abs=mean(abs(d) for d in effects),
            brier_gain=mean(gains),
            gain_min=min(omitted, default=None),
            gain_max=max(omitted, default=None),
        )
    return dict(
        importance=importance,
        within_year_auc=within_year_auc(rows, method),
        station_brier=mean(mean(v) for v in per_station.values()),
        mean_probability=mean(r["probabilities"][method] for r in rows),
        gain_vs_frequency=mean((r["probabilities"]["frequency"] - r["actual"]) ** 2 for r in rows)
        - brier,
    )


def _score(cases: list[Data], panel: str, horizon: int | None) -> Data:
    # A season represents the union of the four decisions. Its maximum score
    # is only a way to count alerts, never an estimated probability of loss.
    issued = []
    for r in cases:
        available = [
            i[panel]
            for i in r["issues"]
            if (horizon is None or i["horizon"] == horizon)
            and i[panel]["probabilities"] is not None
        ]
        if not available:
            continue
        scores = {k: max(f["probabilities"][k] for f in available) for k in METHODS}
        issued.append(
            dict(
                station=r["station"],
                year=r["year"],
                actual=r["actual"],
                probabilities=scores,
                effects=available[0]["effects"] if horizon else {},
            )
        )
    verified = [r for r in issued if r["actual"] is not None]
    actual = [r["actual"] for r in verified]
    methods = {}
    for name in METHODS:
        p = [r["probabilities"][name] for r in verified]
        unknown = [r["probabilities"][name] for r in issued if r["actual"] is None]
        result: Data = dict(
            brier=None,
            auc=None,
            station_brier=None,
            within_year_auc=None,
            mean_probability=None,
            gain_vs_frequency=None,
            importance={},
            curve=_curve(p, actual, unknown),
        )
        if verified and horizon is not None:
            stats = forecast_metrics.score("drop_10", actual, p)
            result.update(brier=stats["brier"], auc=stats["auc"])
            result.update(_evidence(verified, name, result["brier"]))
        methods[name] = result
    return dict(
        horizon=horizon,
        total=len(cases),
        predicted=len(issued),
        n=len(verified),
        positives=sum(actual),
        station_years=len({(r["station"], r["year"]) for r in verified}),
        methods=methods,
    )


def common(r: Data, panel: str) -> bool:
    return r["actual"] is not None and all(
        i[panel]["probabilities"] is not None for i in r["issues"]
    )


def cohorts(sites: list[Data], panel: str, year: int | None = None) -> Iterable[Data]:
    for s in sites:
        if panel == "satellite" and not s["vineyard"]:
            continue
        for r in s["seasons"]:
            if year is None or r["year"] == year:
                yield r | dict(department=s["code"], station=s["station"], region=s["region"])


def summary(sites: list[Data], year: int | None = None) -> Data:
    result: Data = {}
    for panel in PANELS:
        cases = list(cohorts(sites, panel, year))
        shared = [r for r in cases if common(r, panel)]
        result[panel] = {
            scope: dict(
                dates=[_score(rows, panel, h) for h in HORIZONS], season=_score(rows, panel, None)
            )
            for scope, rows in (("common", shared), ("all", cases))
        }
    return result


def compare(source: Data, predictions: dict[str, list[Data]]) -> Data:
    sites = align(source, predictions)
    return dict(
        sites=sites,
        summary=summary(sites),
        annual={str(y): summary(sites, y) for y in coverage.YEARS},
    )
