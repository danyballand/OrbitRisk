"""Matched tests of soil and vegetation signals on the frozen multirisk design."""

from collections.abc import Callable
from datetime import date
from statistics import fmean
from typing import Any

from orbitrisk.timeseries import (
    coverage,
    dated,
    phenology_models,
    wine_calendar,
    wine_hazards,
    wine_local_models,
    wine_risks,
)

Data = dict[str, Any]
Trial = wine_risks.Trial
Signals = Callable[[str, int, int, date, str], Data]
MULTI = wine_hazards.FULL
WATER = wine_local_models.SOIL
MODIS = wine_local_models.VEGETATION
SENTINEL = ["s2_ndvi", "s2_ndmi"]
ENVIRONMENT = MULTI + WATER + MODIS
MODELS = {
    "regional": {
        "frequency": [],
        "multi": MULTI,
        "soil": MULTI + WATER,
        "vegetation": MULTI + MODIS,
        "environment": ENVIRONMENT,
    },
    "dated": {"frequency": [], "multi": MULTI, "sentinel": MULTI + SENTINEL},
    "combined": {
        "frequency": [],
        "multi": MULTI,
        "sentinel": MULTI + SENTINEL,
        "environment": ENVIRONMENT,
        "fusion": ENVIRONMENT + SENTINEL,
    },
}
OUTSIDE = "Département hors des dix vignobles pilotes."
NO_HISTORY = "Historique insuffisant hors région et stations partagées."


def fit(
    panel: str,
    fold: Data,
    accepted: dict[str, list[Data]],
    signals: Signals,
    *,
    methods: dict[str, list[str]] | None = None,
) -> tuple[dict[Trial, Data], Data]:
    """The weather baseline is refit on the exact same rows as every augmentation."""
    h = fold["horizon"]
    cutoff = date.fromisoformat(fold["as_of"])
    inputs: dict[str, list[Data]] = {"train": [], "test": []}
    skipped: dict[str, list[Data]] = {"train": [], "test": []}
    results: dict[Trial, Data] = {}
    for part in inputs:
        for row in accepted[part]:
            code, year = row["department"], row["year"]
            signal = signals(code, year, h, cutoff, panel)
            reason = signal["reason"]
            if part == "test":
                results[code, year, h] = dict(probabilities=None, reason=reason)
            if reason:
                skipped[part].append(dict(index=row["index"], reason=reason))
                continue
            if panel == "dated" and (
                set(signal["x"]) != set(SENTINEL)
                or not signal["available"]
                or signal["available"] >= fold["as_of"]
            ):
                raise ValueError("Édition ou variables incompatibles avec le volet daté.")
            inputs[part].append(dict(row, x=row["x"] | signal["x"]))

    train, test = inputs["train"], inputs["test"]
    years = sorted({r["year"] for r in train})
    labels = [r["y"] for r in train]
    meta = dict(train_n=len(train), last_year=years[-1] if years else None)
    abstain = None
    if len(train) < dated.MIN_TRAIN or len(years) < 2 or set(labels) != {0, 1}:
        abstain = NO_HISTORY
    elif not test:
        abstain = "Aucun département admissible pour cette échéance."
    for result in results.values():
        result.update(**meta, reason=result["reason"] or abstain)
        if result["reason"] is None:
            result["probabilities"] = {}
    models: Data = {}
    if abstain is None:
        for name, keys in (MODELS[panel] if methods is None else methods).items():
            if name == "frequency":
                frequency = fmean(labels)
                models[name] = dict(probability=frequency)
                values = [frequency] * len(test)
            else:
                values, models[name] = phenology_models._predict(keys, train, test)
            for row, p in zip(test, values, strict=True):
                if not 0 <= p <= 1:
                    raise ValueError("Probabilité hors limites.")
                results[row["department"], row["year"], h]["probabilities"][name] = p

    return results, dict(
        **meta,
        panel=panel,
        as_of=fold["as_of"],
        region=fold["region"],
        horizon=h,
        train_years=years,
        train_positives=sum(labels),
        reason=abstain,
        train_indices=[r["index"] for r in train],
        test_indices=[r["index"] for r in test],
        skipped=skipped,
        models=models,
    )


def replay(
    folds: list[Data], samples: wine_risks.Lookup, stations: dict[str, str], signals: Signals
) -> tuple[dict[Trial, Data], list[Data]]:
    results: dict[Trial, Data] = {}
    fits = []
    seen = set()
    for i, fold in enumerate(folds):
        group = fold["as_of"], fold["region"]
        accepted, _, _, excluded = wine_risks.prepare(fold, samples, stations)
        if group in seen:
            raise ValueError("Région et échéance dupliquées.")
        seen.add(group)
        for panel in MODELS:
            predictions, audit = fit(panel, fold, accepted, signals)
            for key, result in predictions.items():
                results.setdefault(key, {})[panel] = result
            fits.append(audit | dict(fold=i, excluded_stations=sorted(excluded)))
    return results, fits


def join(
    reference: Data, results: dict[Trial, Data], observations: Callable[[str, int, int], Data]
) -> list[Data]:
    """Only now access the held-out outcomes. Preserve unissued dates for coverage."""
    pending = results.copy()
    sites = []
    for site in reference["sites"]:
        code = site["code"]
        seasons = []
        for season in site["seasons"]:
            year = season["year"]
            issues = []
            for src in season["issues"]:
                h = src["horizon"]
                signals = observations(code, year, h)
                panels = pending.pop((code, year, h), None)
                if panels is None:
                    if src["probabilities"] is not None:
                        raise ValueError("Échéance multirisque manquante.")
                    panels = {
                        p: dict(probabilities=None, reason=src["reason"], train_n=0, last_year=None)
                        for p in MODELS
                    }
                for p, result in panels.items():
                    if p != "regional" and not site["vineyard"]:
                        result["reason"] = OUTSIDE
                    result["sentinel"] = signals.get(p)
                fields = ("as_of", "horizon", "area_ha", "area_year", "weather_available")
                issues.append(
                    {k: src[k] for k in fields}
                    | dict(environment=signals["environment"], panels=panels)
                )
            seasons.append(season | dict(issues=issues))
        sites.append(site | dict(seasons=seasons))
    if pending:
        raise ValueError("Prévisions sans référence multirisque.")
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
            common=all(t["panels"][panel]["probabilities"] is not None for t in r["issues"]),
            **{k: v for k, v in issue.items() if k not in ("panels", "environment")},
            **issue["panels"][panel],
            panel=panel,
            environment=issue["environment"] if panel != "dated" else None,
        )
        for s in sites
        for r in s["seasons"]
        for issue in r["issues"]
        if panel == "regional" or s["vineyard"]
    ]


def _stability(panel: str, h: int, pool: list[Data]) -> list[Data]:
    """Rescore verified forecasts separately by horizon, even for sparse pilots."""
    tested = [
        r for r in pool if r["horizon"] == h and r["actual"] is not None and r["probabilities"]
    ]
    groups: dict[tuple[str, int], list[Data]] = {}
    for r in tested:
        groups.setdefault((r["station"], r["year"]), []).append(r)
    methods = MODELS[panel]
    cells = [wine_risks.score(rows, methods)["brier"] for rows in groups.values()]
    output = []
    for excluded in [None, *coverage.YEARS]:
        subset = [r for r in tested if r["year"] != excluded]
        stats = wine_risks.score(subset, methods)
        for name, brier in stats["brier"].items():
            output.append(
                dict(
                    panel=panel,
                    horizon=h,
                    model=name,
                    except_year=excluded,
                    n=stats["n"],
                    brier=brier,
                    gain_vs_multi=stats["brier"]["multi"] - brier if brier is not None else None,
                    equal_station_year=fmean(c[name] for c in cells)
                    if cells and excluded is None
                    else None,
                )
            )
    return output


def evaluate(sites: list[Data]) -> Data:
    def by_issue(panel: str, items: list[Data]) -> Data:
        return {
            str(h): wine_risks.score([r for r in items if r["horizon"] == h], MODELS[panel])
            for h in wine_calendar.HORIZONS
        }

    out: Data = dict(summary={}, annual={}, common={}, stability=[])
    for panel in MODELS:
        roster = rows(sites, panel)
        out["summary"][panel] = by_issue(panel, roster)
        out["annual"][panel] = {
            str(y): by_issue(panel, [r for r in roster if r["year"] == y]) for y in coverage.YEARS
        }
        out["common"][panel] = by_issue(panel, [r for r in roster if r["common"]])
        for h in wine_calendar.HORIZONS:
            out["stability"].extend(_stability(panel, h, roster))
    return out
