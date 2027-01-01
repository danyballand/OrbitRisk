"""Reissue July vineyard forecasts against trailing same-station spring medians."""

from datetime import date
from statistics import mean, median
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import backtest, coverage, dated, fields, phenology_models, spring

Data = dict[str, Any]
WINDOW = 5
MIN_HISTORY = 3
DELTAS = ["delta_" + key for key in spring.WEATHER]
MODELS = {
    "raw": spring.WEATHER,
    "anomaly": DELTAS,
    "both": [*spring.WEATHER, *DELTAS],
}


def project(weather: dict[str, Data], station: str, year: int, cutoff: date) -> Data:
    """Only use eligible editions at the fold cutoff, on one common set of prior springs."""
    if cutoff != date(cutoff.year, 7, 1) or year > cutoff.year:
        raise ValueError("Échéance de juillet incompatible.")
    history = {}
    for y in range(max(coverage.START, year - WINDOW), year):
        raw = weather.get(f"{station}-{y}")
        if raw is not None:
            row = coverage._weather(raw, station, y, cutoff)
            if not row["reason"]:
                history[y] = row
    reference = {}
    if len(history) >= MIN_HISTORY:
        reference = {k: median(r[k] for r in history.values()) for k in spring.WEATHER}

    raw = weather.get(f"{station}-{year}")
    current = coverage._weather(raw, station, year, cutoff) if raw is not None else None
    reason = current["reason"] if current else "Relevés de printemps absents."
    x = {k: current[k] for k in spring.WEATHER} if current and not reason else {}
    if not reason and not reference:
        reason = "Moins de trois printemps valides sur les cinq précédents à cette station."
    return dict(
        x=x,
        reference=reference,
        delta={k: x[k] - reference[k] for k in spring.WEATHER} if x and reference else {},
        years=list(history),
        reason=reason,
        available=max([current["available"], *(r["available"] for r in history.values())])
        if current and not reason
        else None,
    )


def _sample(code: str, year: int, station: str, climate: Data) -> Data:
    return dict(
        department=code,
        station=station,
        year=year,
        years=climate["years"],
        reference=climate["reference"],
        available=climate["available"],
        x=climate["x"] | {"delta_" + k: v for k, v in climate["delta"].items()},
    )


def _fit(
    region: str,
    cutoff: date,
    history: list[Data],
    batch: list[Data],
    *,
    methods: dict[str, list[str]] | None = None,
    samples: list[Data] | None = None,
) -> Data:
    """Assign paired predictions to batch in place, optionally using richer feature vectors."""
    train = [r for r in history if fields.REGIONS[r["department"]] != region]
    test = (
        samples
        if samples is not None
        else [_sample(r["department"], r["year"], r["station"], r["climate"]) for r in batch]
    )
    if len(test) != len(batch) or any(
        t["department"] != r["department"] or t["year"] != r["year"]
        for t, r in zip(test, batch, strict=True)
    ):
        raise ValueError("Échantillon de test et prévisions non appariés.")
    if any(r["year"] > cutoff.year - 2 for r in train) or any(
        r["year"] != cutoff.year or fields.REGIONS[r["department"]] != region for r in test
    ):
        raise ValueError("Région ou campagne de test incompatible.")
    if any(not r["available"] or r["available"] >= cutoff.isoformat() for r in train + test):
        raise ValueError("Édition indisponible avant le 1er juillet.")
    years = sorted({r["year"] for r in train})
    last = max(years, default=None)
    audit: Data = dict(
        as_of=cutoff.isoformat(),
        region=region,
        train=train,
        test=test,
        train_n=len(train),
        train_years=years,
        last_year=last,
        models={},
        frequency=None,
        reason=None,
    )
    for r in batch:
        r.update(train_n=len(train), last_year=last)
    if len(train) < dated.MIN_TRAIN or len(years) < 2 or len({r["y"] for r in train}) < 2:
        audit["reason"] = "Historique hors région insuffisant à cette date."
        for r in batch:
            r["reason"] = audit["reason"]
        return audit
    audit["frequency"] = mean(r["y"] for r in train)
    for r in batch:
        r["probabilities"] = dict(frequency=audit["frequency"])
    for method, keys in (MODELS if methods is None else methods).items():
        values, audit["models"][method] = phenology_models._predict(keys, train, test)
        for r, p in zip(batch, values, strict=True):
            r["probabilities"][method] = p
    return audit


def replay(
    sites: list[Data], weather: dict[str, Data], snapshot: harvest.Snapshot, versions: Data
) -> tuple[list[Data], list[Data]]:
    """All four comparisons use the same test and training cases in each held-out region."""
    stations = {s["code"]: s["station"] for s in sites}
    if (
        set(stations) != harvest.DEPARTMENTS
        or len(stations) != len(sites)
        or any(fields.REGIONS[s["code"]] != s["region"] for s in sites)
    ):
        raise ValueError("Réseau météo incomplet, dupliqué ou hors région.")
    records = {(r.department, r.year): r for r in snapshot.records if r.crop == "wine"}
    rows: list[Data] = []
    folds = []
    for year in coverage.YEARS:
        cutoff = date(year, 7, 1)
        # Recompute trailing medians at every issue, including historical training years.
        prior_years = range(coverage.START + MIN_HISTORY, year - 1)
        readings = {
            (station, y): project(weather, station, y, cutoff)
            for station in set(stations.values())
            for y in [*prior_years, year]
        }
        history = []
        batches: dict[str, list[Data]] = {}
        for code, station in sorted(stations.items()):
            for y in prior_years:
                climate = readings[station, y]
                if climate["reason"] or (code, y) not in records:
                    continue
                target = dated.label(records[code, y], records, versions, cutoff)
                if target is not None:
                    sample = _sample(code, y, station, climate)
                    sample.update(
                        y=target["actual"], available=max(sample["available"], target["available"])
                    )
                    history.append(sample)

            area = coverage._vineyard(code, cutoff, records, versions)
            climate = readings[station, year]
            reason = climate["reason"]
            if area["area_ha"] is None:
                reason = "Aucune surface viticole positive documentée de N−6 à N−2."
            current = area | dict(
                department=code,
                year=year,
                station=station,
                as_of=cutoff.isoformat(),
                climate=climate,
                probabilities=None,
                train_n=0,
                last_year=None,
                reason=reason,
            )
            rows.append(current)
            if reason is None:
                batches.setdefault(fields.REGIONS[code], []).append(current)
        for region in backtest.REGIONS:
            if region in batches:
                folds.append(_fit(region, cutoff, history, batches[region]))

    # Observed outcomes stay separate until the entire forecast panel has been frozen.
    for r in rows:
        record = records.get((r["department"], r["year"]))
        result = dated.label(record, records, versions, None) if record is not None else None
        r.update(
            actual=result["actual"] if result else None,
            change_pct=result["change_pct"] if result else None,
        )
    return rows, folds
