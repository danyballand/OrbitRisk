"""Evaluate paired weather/imagery models without observing the test harvest."""

from datetime import date
from statistics import fmean
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import coverage, dated, frost_pairs, phenology_models

Data = dict[str, Any]
PANELS = ("dated", "retrospective")
WEATHER = ["frost_days", "late_frost", "last_frost"]
MODELS = {"weather": WEATHER, "imagery": [*WEATHER, "ndvi_change", "ndmi_change"]}


def spring_features(days: list[str], year: int) -> dict[str, int]:
    spring = [date.fromisoformat(d) for d in days if date.fromisoformat(d).month <= 4]
    return dict(
        frost_days=len(spring),
        late_frost=sum(day.month == 4 for day in spring),
        last_frost=(spring[-1] - date(year, 3, 1)).days + 1 if spring else 0,
    )


def features(signal: Data, cutoff: date, panel: str) -> tuple[Data | None, str | None]:
    if panel not in PANELS or cutoff != date(cutoff.year, 8, 1) or signal["year"] > cutoff.year:
        raise ValueError("Échéance ou volet de comparaison inconnu.")
    local = "window_dates" in signal
    if local and panel == "dated":
        return None, "Les minima locaux révisés sont réservés au volet rétrospectif."
    if not local and (
        not signal["weather_available"] or signal["weather_available"] >= cutoff.isoformat()
    ):
        return None, "Édition météo indisponible à cette date."
    if set(signal["missing"]) & {3, 4}:
        return None, "Températures de mars ou avril incomplètes."
    if not signal["groups"]:
        return None, "Aucune paire d’images admissible."
    pairs = frost_pairs.select(signal["groups"], cutoff.isoformat() if panel == "dated" else None)
    if not pairs:
        return None, "Éditions des images trop tardives pour cette échéance."
    if local:
        # Count each window once, irrespective of how many images surround a frost.
        windows = [spring_features(days, signal["year"]) for days in signal["window_dates"]]
        if not windows:
            return None, "Aucune fenêtre avec températures locales complètes."
        weather: Data = {k: fmean(w[k] for w in windows) for k in WEATHER}
    else:
        weather = spring_features(signal["dates"], signal["year"])
    x = weather | {
        name + "_change": fmean(p[name]["delta"] for p in pairs) for name in frost_pairs.NAMES
    }
    return dict(
        **{k: signal[k] for k in ("year", "department", "region", "station", "weather_available")},
        x=x,
        available=None if local else max(p["available"] for p in pairs),
        pairs=[[p["before"]["key"], p["after"]["key"]] for p in pairs],
    ), None


def predict(
    signals: list[Data], records: dict[dated.Key, harvest.Observation], versions: Data
) -> tuple[dict[dated.Key, Data], list[Data]]:
    output: dict[dated.Key, Data] = {}
    fits = []
    for year in coverage.YEARS:
        cutoff = date(year, 8, 1)
        for panel in PANELS:
            history = []
            targets: dict[str, list[Data]] = {}
            for s in signals:
                key = s["department"], s["year"]
                if s["year"] != year and s["year"] > year - 2:
                    continue
                case, reason = features(s, cutoff, panel)
                if s["year"] == year:
                    output.setdefault(key, {})[panel] = dict(
                        weather=None, imagery=None, train_n=0, last_year=None, reason=reason
                    )
                    if case:
                        targets.setdefault(s["region"], []).append(case)
                elif case and key in records:
                    label = dated.label(records[key], records, versions, cutoff)
                    if label:
                        history.append(
                            case | dict(y=label["actual"], label_available=label["available"])
                        )
            for region, batch in targets.items():
                sample = [r for r in history if r["region"] != region]
                years = sorted({r["year"] for r in sample})
                reason = None
                if (
                    len(sample) < dated.MIN_TRAIN
                    or len(years) < 2
                    or {r["y"] for r in sample} != {0, 1}
                ):
                    reason = "Historique hors région insuffisant pour les deux modèles."
                info = dict(
                    reason=reason, train_n=len(sample), last_year=years[-1] if years else None
                )
                audit: Data = dict(
                    **info,
                    panel=panel,
                    as_of=cutoff.isoformat(),
                    region=region,
                    train=sample,
                    test=batch,
                    models={},
                )
                for r in batch:
                    output[r["department"], year][panel].update(info)
                if reason is None:
                    for m, columns in MODELS.items():
                        scores, audit["models"][m] = phenology_models._predict(
                            columns, sample, batch
                        )
                        for case, p in zip(batch, scores, strict=True):
                            if not 0 <= p <= 1:
                                raise ValueError("Probabilité hors limites.")
                            output[case["department"], year][panel][m] = p
                fits.append(audit)
    return output, fits


def unique(season: Data) -> list[Data]:
    return frost_pairs.select([[p] for e in season["episodes"] for p in e["pairs"]])


def evaluate(rows: list[Data], panel: str) -> Data:
    predicted = [r for r in rows if r["predictions"][panel]["imagery"] is not None]
    cases = [r for r in predicted if r["actual"] is not None]
    return dict(
        predicted=len(predicted),
        n=len(cases),
        positives=sum(r["actual"] for r in cases),
        **{
            "brier_" + m: fmean((r["predictions"][panel][m] - r["actual"]) ** 2 for r in cases)
            if cases
            else None
            for m in MODELS
        },
    )


def backtest(
    sites: list[Data], signals: list[Data], snapshot: harvest.Snapshot, versions: Data
) -> tuple[Data, list[Data]]:
    records = {(r.department, r.year): r for r in snapshot.records if r.crop == "wine"}
    index = {(s["department"], s["year"]): s for s in signals}
    if len(index) != len(signals):
        raise ValueError("Campagne départementale dupliquée.")
    predictions, fits = predict(signals, records, versions)
    # No held-out yield has been used to construct or select any pair or model.
    rows = []
    for site in sites:
        for r in site["seasons"]:
            key = site["code"], r["year"]
            signal = index.pop(key)
            if signal["region"] != site["region"] or signal["station"] != site["station"]:
                raise ValueError("Site ou région incompatible.")
            result = dated.label(records[key], records, versions, None) if key in records else None
            before = {
                p: dict(
                    weather=None,
                    imagery=None,
                    train_n=0,
                    last_year=None,
                    reason="Campagne historique antérieure à la période de test.",
                )
                for p in PANELS
            }
            r.update(
                predictions=predictions.pop(key) if r["year"] in coverage.YEARS else before,
                actual=result["actual"] if result else None,
                change_pct=result["change_pct"] if result else None,
            )
            rows.append(r)
    if index or predictions:
        raise ValueError("Observation sans campagne de référence.")
    events = [e for r in rows for e in r["episodes"]]
    pairs = [p for r in rows for p in unique(r)]
    matched = [r for r in rows if unique(r)]
    summary = dict(
        seasons=len(rows),
        with_frost=sum(bool(r["episodes"]) for r in rows),
        episodes=len(events),
        matched_episodes=sum(bool(e["pairs"]) for e in events),
        pairs=len(pairs),
        parcels=sum(len(p["parcels"]) for p in pairs),
        matched_seasons=len(matched),
        timely_seasons=sum(any(p["timely"] for p in unique(r)) for r in matched),
        **{p: evaluate(rows, p) for p in PANELS},
    )
    return summary, fits
