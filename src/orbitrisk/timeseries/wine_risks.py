"""Refit the eight matched wine forecasts, then score each issue date separately."""

from collections.abc import Iterable
from datetime import date
from math import isfinite
from statistics import fmean
from typing import Any

from orbitrisk.timeseries import (
    coverage,
    dated,
    fields,
    phenology_models,
    wine_calendar,
    wine_hazards,
    wine_models,
)

Data = dict[str, Any]
Lookup = dict[tuple[str, int, int], Data]
Trial = tuple[str, int, int]


def prepare(
    fold: Data, samples: Lookup, stations: dict[str, str]
) -> tuple[dict[str, list[Data]], dict[str, list[Data]], dict[Trial, Data], set[str]]:
    """Use only the original vintage's training labels. All methods use the same cases."""
    horizon, region = fold["horizon"], fold["region"]
    wine_models._validate(fold, "weather", wine_models._features("weather", horizon))
    cutoff = date.fromisoformat(fold["as_of"])
    excluded = {station for code, station in stations.items() if fields.REGIONS[code] == region}
    accepted: dict[str, list[Data]] = {"train": [], "test": []}
    skipped: dict[str, list[Data]] = {"train": [], "test": []}
    results: dict[Trial, Data] = {}
    for part in ("train", "test"):
        for i, row in enumerate(fold[part]):
            code, year, station = row["department"], row["year"], row["station"]
            if stations[code] != station or (part == "test" and ("y" in row or "actual" in row)):
                raise ValueError("Échantillon ou station incompatible avec la prévision.")
            sample = samples[station, year, horizon]
            if sample["available"] > row["available"] or sample["available"] >= cutoff.isoformat():
                raise ValueError("Édition journalière indisponible à cette échéance.")
            reason = sample["reason"]
            if part == "train" and station in excluded:
                reason = "Station partagée avec la région testée."
            if part == "test":
                results[code, year, horizon] = dict(
                    reason=reason,
                    available=row["available"],
                    probabilities=None,
                    effects=None,
                )
            if reason:
                skipped[part].append(dict(index=i, reason=reason))
                continue
            x = {"raw_" + k: v for k, v in row["x"].items()} | sample["observed"]["x"]
            accepted[part].append(dict(row, index=i, x=x))
    return accepted, skipped, results, excluded


def fit(fold: Data, samples: Lookup, stations: dict[str, str]) -> tuple[dict[Trial, Data], Data]:
    accepted, skipped, results, excluded = prepare(fold, samples, stations)
    region, horizon = fold["region"], fold["horizon"]
    train, test = accepted["train"], accepted["test"]
    years = sorted({r["year"] for r in train})
    labels = [r["y"] for r in train]
    metadata = dict(train_n=len(train), last_year=years[-1] if years else None)
    reason = None
    if len(train) < dated.MIN_TRAIN or len(years) < 2 or set(labels) != {0, 1}:
        reason = "Historique insuffisant hors région et stations partagées."
    elif not test:
        reason = "Aucun département admissible pour cette échéance."
    for prediction in results.values():
        prediction.update(**metadata, reason=prediction["reason"] or reason)
    models: Data = {}
    if reason is None:
        frequency = fmean(labels)
        scores = {"frequency": [frequency] * len(test)}
        models["frequency"] = dict(probability=frequency)
        for name, columns in wine_hazards.MODELS.items():
            if name != "frequency":
                scores[name], models[name] = phenology_models._predict(columns, train, test)
        for i, row in enumerate(test):
            probabilities = {name: preds[i] for name, preds in scores.items()}
            if any(not 0 <= p <= 1 for p in probabilities.values()):
                raise ValueError("Probabilité hors limites.")
            effects = {
                k: probabilities["multi"] - probabilities["no_" + k] for k in wine_hazards.GROUPS
            }
            results[row["department"], row["year"], horizon].update(
                probabilities=probabilities, effects=effects
            )
    return results, dict(
        **metadata,
        train_years=years,
        train_positives=sum(labels),
        region=region,
        as_of=fold["as_of"],
        horizon=horizon,
        reason=reason,
        excluded_stations=sorted(excluded),
        train_indices=[r["index"] for r in train],
        test_indices=[r["index"] for r in test],
        skipped=skipped,
        models=models,
    )


def replay(
    folds: list[Data], samples: Lookup, stations: dict[str, str]
) -> tuple[dict[Trial, Data], list[Data]]:
    results: dict[Trial, Data] = {}
    fits = []
    seen = set()
    for i, fold in enumerate(folds):
        group = fold["as_of"], fold["region"]
        predictions, audit = fit(fold, samples, stations)
        if group in seen or predictions.keys() & results.keys():
            raise ValueError("Prévisions régionales dupliquées.")
        seen.add(group)
        results.update(predictions)
        fits.append(audit | dict(fold=i))
    return results, fits


def join(reference: Data, samples: Lookup, results: dict[Trial, Data]) -> list[Data]:
    """Only now access the held-out harvests, including absent labels and abstentions."""
    pending = results.copy()
    sites = []
    for site in reference["sites"]:
        code, station = site["code"], site["station"]
        seasons = []
        for season in site["seasons"]:
            year = season["year"]
            issues = []
            for original in season["issues"]:
                h = original["horizon"]
                sample = samples[station, year, h]
                if sample["available"] != original["available"] or (
                    sample["available"] >= original["as_of"]
                ):
                    raise ValueError("Versions de la météo incompatibles.")
                key = code, year, h
                if original["weather"]["reason"] is None:
                    prediction = pending.pop(key)
                else:
                    prediction = dict(
                        available=sample["available"],
                        probabilities=None,
                        effects=None,
                        train_n=0,
                        last_year=None,
                        reason=original["weather"]["reason"],
                    )
                issues.append(
                    prediction
                    | dict(
                        as_of=original["as_of"],
                        horizon=h,
                        area_year=original["area_year"],
                        area_ha=original["area_ha"],
                        observed=sample["observed"],
                        temp_pct=sample["temp_pct"],
                        rain_pct=sample["rain_pct"],
                        weather_available=sample["available"],
                    )
                )
            if [r["horizon"] for r in issues] != list(wine_calendar.HORIZONS):
                raise ValueError("Échéances manquantes ou désordonnées.")
            seasons.append(
                dict(
                    year=year,
                    issues=issues,
                    actual=season["actual"],
                    change_pct=season["change_pct"],
                )
            )
        if [r["year"] for r in seasons] != list(coverage.YEARS):
            raise ValueError("Campagnes incomplètes.")
        sites.append({k: v for k, v in site.items() if k != "seasons"} | dict(seasons=seasons))
    if pending:
        raise ValueError("Prévision sans département.")
    return sites


def rows(sites: list[Data]) -> list[Data]:
    return [
        dict(
            department=s["code"],
            region=s["region"],
            station=s["station"],
            year=r["year"],
            actual=r["actual"],
            change_pct=r["change_pct"],
            common=all(t["probabilities"] is not None for t in r["issues"]),
            **issue,
        )
        for s in sites
        for r in s["seasons"]
        for issue in r["issues"]
    ]


def score(roster: list[Data], models: Iterable[str] = wine_hazards.MODELS) -> Data:
    if len({r["horizon"] for r in roster}) > 1:
        raise ValueError("Ne pas compter plusieurs fois la même récolte à différentes échéances.")
    if len({(r["department"], r["year"]) for r in roster}) != len(roster):
        raise ValueError("Récolte dupliquée dans un bilan.")
    issued = [r for r in roster if r["probabilities"] is not None]
    verified = [r for r in issued if r["actual"] is not None]
    scores: Data = {}
    for name in models:
        losses = [(r["probabilities"][name] - r["actual"]) ** 2 for r in verified]
        if not all(isfinite(v) and 0 <= v <= 1 for v in losses):
            raise ValueError("Erreur quadratique invalide.")
        scores[name] = fmean(losses) if losses else None
    return dict(
        n=len(verified),
        issued=len(issued),
        positives=sum(r["actual"] for r in verified),
        departments=len({r["department"] for r in verified}),
        station_years=len({(r["station"], r["year"]) for r in verified}),
        brier=scores,
    )


def evaluate(sites: list[Data]) -> Data:
    pool = rows(sites)

    def by_issue(items: list[Data]) -> Data:
        return {
            str(h): score([r for r in items if r["horizon"] == h]) for h in wine_calendar.HORIZONS
        }

    return dict(
        stability=stability(sites),
        summary=by_issue(pool),
        annual={str(y): by_issue([r for r in pool if r["year"] == y]) for y in coverage.YEARS},
        common=by_issue([r for r in pool if r["common"]]),
        large=by_issue([r for r in pool if (r["area_ha"] or 0) >= coverage.MIN_AREA]),
        high_coverage=by_issue([r for r in pool if min(r["temp_pct"], r["rain_pct"]) >= 98]),
    )


def stability(sites: list[Data]) -> list[Data]:
    """Rescore identical harvests. Never use these retrospective subsets to select a model."""
    common = [r for r in rows(sites) if r["common"] and r["actual"] is not None]
    output = []
    for h in wine_calendar.HORIZONS:
        tested = [r for r in common if r["horizon"] == h]
        by_station: dict[tuple[str, int], list[Data]] = {}
        for r in tested:
            by_station.setdefault((r["station"], r["year"]), []).append(r)
        # A station-year contributes one mean loss, even if it serves many departments.
        cells = [score(members) for members in by_station.values()]
        balanced = {
            k: fmean(c["brier"][k] for c in cells) if cells else None for k in wine_hazards.MODELS
        }

        cohorts: list[tuple[str, int | None, list[Data]]] = [
            ("all", None, tested),
            ("equal_station_year", None, tested),
        ]
        for y in coverage.YEARS:
            cohorts.append(("only", y, [r for r in tested if r["year"] == y]))
            cohorts.append(("except", y, [r for r in tested if r["year"] != y]))
        for scope, year, subset in cohorts:
            stats = score(subset)
            brier = balanced if scope == "equal_station_year" else stats["brier"]
            weather, multi = brier["weather"], brier["multi"]
            output.append(
                dict(
                    horizon=h,
                    scope=scope,
                    year=year,
                    n=stats["n"],
                    station_years=stats["station_years"],
                    **{"brier_" + k: v for k, v in brier.items()},
                    gain_vs_weather=weather - multi
                    if weather is not None and multi is not None
                    else None,
                )
            )
    return output
