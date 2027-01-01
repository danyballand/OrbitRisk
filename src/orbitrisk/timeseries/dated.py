"""Reissue July forecasts from earlier versions only. Score final yields in a second pass."""

from datetime import date
from math import fsum, isfinite
from statistics import median
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import fields, phenology_models, training

Data = dict[str, Any]
Key = tuple[str, int]
YEARS = fields.YEARS
START = 2018
MIN_HISTORY = 2
MIN_TRAIN = 10
INDICES = ("ndvi", "ndmi")
MODELS = {scope: ["temp_c", scope + "_ndvi", scope + "_ndmi"] for scope in ("single", "multi")}
# Predefined screening rule. No estimated probability and no label-based tuning.
HOT = 1.0
DECLINE = 0.05


def known(day: str | None, observed: date, cutoff: date) -> bool:
    if day is None:
        return False
    issued = date.fromisoformat(day)
    if issued < observed:
        raise ValueError("Édition antérieure à la mesure.")
    return issued < cutoff


def visible_month(record: Data, cutoff: date) -> Data:
    """Project a campaign into the information set at the requested forecast date."""
    year = record["year"]
    if year > cutoff.year or cutoff != date(cutoff.year, 7, 1):
        raise ValueError("Campagne ou échéance incompatible.")
    weather = dict(record["weather"])
    if not known(weather["available"], date(year, 5, 31), cutoff) or not known(
        weather.get("station_available"), date(2018, 1, 1), cutoff
    ):
        weather.update(temp_c=None, min_c=None, max_c=None)
    if weather["temp_c"] is not None and not isfinite(weather["temp_c"]):
        raise ValueError("Température invalide.")
    if [s["half"] for s in record["shots"]] != [1, 2]:
        raise ValueError("Quinzaines de mai incomplètes ou dupliquées.")
    shots = []
    for shot in record["shots"]:
        day = date.fromisoformat(shot["date"])
        if day.year != year or day.month != 5 or (1 if day.day <= 15 else 2) != shot["half"]:
            raise ValueError("Image en dehors de la quinzaine prévue.")
        visible = known(shot["available"], day, cutoff)
        windows = shot["windows"] if visible else []
        reason = None
        if not visible:
            reason = "Version absente ou trop tardive à cette date."
        elif len(windows) != 3:
            raise ValueError("Trois zones sont nécessaires.")
        elif any(w["status"] != "ok" for w in windows):
            reason = "Couverture insuffisante sur au moins une des trois zones."
        elif any(not -1 <= w[k] <= 1 for w in windows for k in INDICES):
            raise ValueError("Indice satellite invalide.")
        shots.append(
            shot | dict(visible=visible, windows=windows, paired=reason is None, reason=reason)
        )
    pairs = [s for s in shots if s["paired"]]
    reason = None
    if not any(s["visible"] for s in shots):
        reason = "Aucune version des images de mai n’est datée avant le 1er juillet."
    elif not pairs:
        reason = "Aucune date de mai n’est exploitable sur les trois zones."
    elif weather["temp_c"] is None:
        reason = "Température de mai indisponible ou incomplète à cette date."
    x: Data = {}
    if not reason:
        x["temp_c"] = weather["temp_c"]
        for k in INDICES:
            x["single_" + k] = fsum(s["windows"][0][k] for s in pairs) / len(pairs)
            x["multi_" + k] = fsum(w[k] for s in pairs for w in s["windows"]) / (3 * len(pairs))
    return dict(year=year, shots=shots, weather=weather, x=x, reason=reason)


def issue(month: Data, past: list[Data]) -> Data:
    year = month["year"]
    years = [m["year"] for m in past]
    if years != list(range(START, year)):
        raise ValueError("Référence passée incomplète ou hors période.")
    history = [m for m in past if m["x"]]
    reason = month["reason"]
    signal = None
    if reason is None and len(history) < MIN_HISTORY:
        reason = "Moins de deux mois de mai antérieurs comparables à cette date."
    if reason is None:
        x = month["x"]
        delta = {k: round(x[k] - median(r["x"][k] for r in history), 6) for k in x}
        hot = delta["temp_c"] >= HOT
        signal = dict(temp_delta=delta["temp_c"], hot=hot)
        for scope in MODELS:
            ndvi, ndmi = (delta[scope + "_" + k] for k in INDICES)
            signal[scope] = dict(
                ndvi=x[scope + "_ndvi"],
                ndmi=x[scope + "_ndmi"],
                ndvi_delta=ndvi,
                ndmi_delta=ndmi,
                alert=sum((hot, ndvi <= -DECLINE, ndmi <= -DECLINE)) >= 2,
            )
    return dict(
        year=year,
        as_of=date(year, 7, 1).isoformat(),
        weather=month["weather"],
        shots=month["shots"],
        history=[m["year"] for m in history],
        reason=reason,
        signal=signal,
    )


def label(
    record: harvest.Observation,
    records: dict[Key, harvest.Observation],
    versions: Data,
    cutoff: date | None,
) -> Data | None:
    """All six annual records must predate training. Final evaluation has no version guard."""
    history = {}
    days = []
    for y in range(record.year - 5, record.year + 1):
        row = records.get((record.department, y))
        if row is None:
            return None
        if row.year != y or row.crop != record.crop or row.department != record.department:
            raise ValueError("Historique de rendement incohérent.")
        day = versions.get(row.source, {}).get("available")
        if cutoff and not known(day, date(y, 1, 1), cutoff):
            return None
        days.append(day)
        if row.yield_ha is None:
            return None
        history[row.department, y] = row.yield_ha
    result = training._outcomes(record, history)
    if result["drop_10"] is None:
        return None
    return dict(
        actual=result["drop_10"],
        change_pct=result["change_pct"],
        available=max(days) if all(days) else None,
    )


def fit(
    cutoff: date, region: str, rows: list[Data], test: list[Data]
) -> tuple[Data, dict[str, Data]]:
    train = [r for r in rows if fields.REGIONS[r["department"]] != region]
    if any(
        r["year"] > cutoff.year - 2
        or not r["available"]
        or date.fromisoformat(r["available"]) >= cutoff
        for r in train
    ):
        raise ValueError("Récolte hors de la période d’apprentissage.")
    if any(fields.REGIONS[r["department"]] != region or r["year"] != cutoff.year for r in test):
        raise ValueError("Région ou campagne de test incompatible.")
    years = {r["year"] for r in train}
    audit: Data = dict(
        as_of=cutoff.isoformat(), region=region, train=train, test=test, models={}, reason=None
    )
    if len(train) < MIN_TRAIN or len(years) < 2 or len({r["y"] for r in train}) < 2:
        audit["reason"] = "Apprentissage hors région insuffisant à cette date."
        return audit, {}
    frequency = sum(r["y"] for r in train) / len(train)
    predictions = {
        r["department"]: dict(train_n=len(train), last_year=max(years), p_frequency=frequency)
        for r in test
    }
    for scope, keys in MODELS.items():
        scores, audit["models"][scope] = phenology_models._predict(keys, train, test)
        for r, p in zip(test, scores, strict=True):
            predictions[r["department"]]["p_" + scope] = p
    return audit, predictions


def score(rows: list[Data]) -> Data:
    eligible = [r for r in rows if r["signal"]]
    tests = [r for r in eligible if r["actual"] is not None]
    positives = sum(r["actual"] for r in tests)
    methods = {}
    for key in ("hot", "single", "multi"):
        alerts = [
            r for r in tests if (r["signal"]["hot"] if key == "hot" else r["signal"][key]["alert"])
        ]
        tp = sum(r["actual"] for r in alerts)
        methods[key] = dict(tp=tp, fp=len(alerts) - tp, fn=positives - tp)
    models = [r for r in tests if r["model"]]
    brier = {
        scope: fsum((r["model"]["p_" + scope] - r["actual"]) ** 2 for r in models) / len(models)
        if models
        else None
        for scope in (*MODELS, "frequency")
    }
    return dict(
        n=len(tests),
        eligible=len(eligible),
        total=len(rows),
        positives=positives,
        methods=methods,
        model_n=len(models),
        brier=brier,
    )


def replay(
    crop: harvest.Crop, sites: list[Data], source: harvest.Snapshot, versions: Data
) -> tuple[Data, list[Data]]:
    """Predict without test yields, then reveal outcomes including unscored campaigns."""
    records = {(r.department, r.year): r for r in source.records if r.crop == crop}
    result: dict[str, Data] = {}
    for site in sites:
        code = site["code"]
        if code in result or site["region"] != fields.REGIONS[code]:
            raise ValueError("Site répété ou région incohérente.")
        result[code] = site | dict(seasons=[])
    audit = []
    for year in YEARS:
        cutoff = date(year, 7, 1)
        candidates = []
        tests: dict[str, list[Data]] = {}
        for site in sites:
            code = site["code"]
            months = [visible_month(m, cutoff) for m in site["seasons"] if m["year"] <= year]
            if not months or months[-1]["year"] != year:
                raise ValueError("Campagne manquante.")
            row = issue(months[-1], months[:-1])
            row.update(
                model=None,
                model_reason=row["reason"]
                or "Aucune version Agreste datée à temps pour entraîner un modèle.",
            )
            result[code]["seasons"].append(row)
            if crop != "wine":
                continue
            if row["signal"]:
                tests.setdefault(site["region"], []).append(
                    dict(department=code, year=year, x=months[-1]["x"])
                )
            for month in months[:-1]:
                y = month["year"]
                observed = records.get((code, y))
                if not month["x"] or y > year - 2 or observed is None:
                    continue
                target = label(observed, records, versions, cutoff)
                if target:
                    candidates.append(
                        dict(
                            department=code,
                            year=y,
                            x=month["x"],
                            y=target["actual"],
                            available=target["available"],
                        )
                    )
        for region, batch in tests.items():
            fold, preds = fit(cutoff, region, candidates, batch)
            audit.append(fold)
            for test in batch:
                code = test["department"]
                result[code]["seasons"][-1].update(
                    model=preds.get(code), model_reason=fold["reason"]
                )
    rows = []
    for code, site in result.items():
        for row in site["seasons"]:
            observed = records.get((code, row["year"]))
            outcome = label(observed, records, versions, None) if observed else None
            row.update(
                actual=outcome["actual"] if outcome else None,
                change_pct=outcome["change_pct"] if outcome else None,
            )
            rows.append(row)
    return dict(
        sites=list(result.values()),
        summary=score(rows),
        annual={str(y): score([r for r in rows if r["year"] == y]) for y in YEARS},
    ), audit
