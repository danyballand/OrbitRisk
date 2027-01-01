"""Out-of-region July forecasts, comparing predictors on identical samples within each panel."""

from datetime import date
from math import fsum, isfinite
from statistics import mean
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import dated, fields, phenology_models

Data = dict[str, Any]
YEARS = dated.YEARS
MONTHS = (3, 4, 5)
WEATHER = ["temp_c", "rain_mm", "frost_days", "hot_days", "hot_spell"]
MAY = ["ndvi", "ndmi"]
SLOPES = ["ndvi_slope", "ndmi_slope"]
# Features, support and hyperparameters are fixed before revealing test outcomes.
PANELS = {
    "weather": {
        "temp": ["temp_c"],
        "rain": ["temp_c", "rain_mm"],
        "frost": ["temp_c", "frost_days"],
        "heat": ["temp_c", "hot_days", "hot_spell"],
        "weather": WEATHER,
    },
    "satellite": {
        "weather": WEATHER,
        "may": ["temp_c", *MAY],
        "combined": [*WEATHER, *MAY],
        "trajectory": [*WEATHER, *MAY, *SLOPES],
    },
}


def _shot(record: Data, year: int, month: int, cutoff: date) -> Data:
    """Retain the audit trail without returning any unissued pixel or statistic."""
    visible = False
    reason = None
    if record["date"] is None:
        if record["scene_id"] or record["available"]:
            raise ValueError("Édition sans date d’acquisition.")
        reason = "Aucune image dans ce créneau."
    else:
        d = date.fromisoformat(record["date"])
        if (d.year, d.month, 1 if d.day <= 15 else 2) != (
            year,
            month,
            record["half"],
        ) or not record["scene_id"]:
            raise ValueError("Acquisition incompatible avec la quinzaine.")
        visible = dated.known(record["available"], d, cutoff)
        if not visible:
            reason = "Édition inconnue ou trop tardive au 1er juillet."
        elif record["status"] != "ok":
            reason = "Couverture insuffisante."
        elif any(not -1 <= record[k] <= 1 for k in MAY):
            raise ValueError("Indice Sentinel-2 invalide.")
    item = {k: record[k] for k in ("half", "date", "available", "scene_id", "url")}
    for k in ("coverage_pct", "key", "sha256"):
        item[k] = record[k] if visible else None
    for k in MAY:
        item[k] = record[k] if reason is None else None
    return item | dict(visible=visible, usable=reason is None, reason=reason)


def _slope(series: list[Data], k: str) -> float | None:
    """OLS, equal month weights at their actual mean acquisition dates, per 30 days."""
    if len(series) < 2 or series[-1]["month"] != 5:
        return None
    centre = mean(r["day"] for r in series)
    weights = [r["day"] - centre for r in series]
    return round(
        30
        * fsum(w * r[k] for w, r in zip(weights, series, strict=True))
        / fsum(w * w for w in weights),
        6,
    )


def project(raw: Data, cutoff: date) -> Data:
    """Project one season into the editions available at this fold's cutoff, not today's."""
    year = raw["year"]
    weather = raw["weather"]
    if year > cutoff.year or (cutoff.month, cutoff.day) != (7, 1):
        raise ValueError("Échéance de juillet incompatible.")
    if [m["month"] for m in raw["months"]] != list(MONTHS) or [
        m["month"] for m in weather["months"]
    ] != list(MONTHS):
        raise ValueError("Mois de printemps manquant ou répété.")
    stamps = [weather["available"], weather["station_available"]]
    for m in weather["months"]:
        stamps.append(m["available"])
        stamps.extend(s["available"] for s in m["sources"])
    available = max(stamps) if all(stamps) else None
    visible = dated.known(available, date(year, 5, 31), cutoff)
    months = []
    for item, w in zip(raw["months"], weather["months"], strict=True):
        m = item["month"]
        if w["year"] != year or [s["half"] for s in item["shots"]] != [1, 2]:
            raise ValueError("Météo ou quinzaines incohérentes.")
        shots = [_shot(s, year, m, cutoff) for s in item["shots"]]
        usable = [s for s in shots if s["usable"]]
        row = {
            k: w[k] if visible else None for k in ("temp_c", "rain_mm", "frost_days", "hot_days")
        }
        row.update(
            month=m,
            shots=shots,
            count=len(usable),
            day=mean(date.fromisoformat(s["date"]).timetuple().tm_yday for s in usable)
            if usable
            else None,
        )
        for k in MAY:
            row[k] = mean(s[k] for s in usable) if usable else None
        months.append(row)
    series = [r for r in months if r["count"]]
    result: Data = dict(
        year=year,
        as_of=cutoff.isoformat(),
        months=months,
        station_name=weather["station_name"],
        station=weather["station"],
        distance_km=weather["distance_km"],
        available=available,
        rain_complete=visible and weather["rain_complete"],
        rain_coverage_pct=weather["rain_coverage_pct"] if visible else None,
    )
    for k in WEATHER[1:]:
        result[k] = weather[k] if visible else None
    for k in MAY:
        result[k + "_slope"] = _slope(series, k)
    return result


def features(row: Data, panel: str, strict: bool = False) -> tuple[Data, str | None]:
    may = row["months"][-1]
    x = {k: row[k] for k in WEATHER[1:]}
    x["temp_c"] = may["temp_c"]
    if not row["available"] or row["available"] >= row["as_of"]:
        return {}, "Édition météo indisponible à cette date."
    if x["rain_mm"] is None or (strict and not row["rain_complete"]):
        return {}, "Relevés de pluie incomplets."
    if any(v is None for v in x.values()):
        return {}, "Relevés de température insuffisants."
    if panel == "satellite":
        if not may["count"]:
            return {}, "Aucune image de mai exploitable à temps."
        if row["ndvi_slope"] is None:
            return {}, "Il manque une mesure en mars ou en avril."
        x.update({k: may[k] for k in MAY})
        x.update({k: row[k] for k in SLOPES})
    if any(v is None or not isfinite(v) for v in x.values()):
        raise ValueError("Variable saisonnière non finie.")
    return x, None


def _fit(
    panel: str, cutoff: date, region: str, train: list[Data], test: list[Data]
) -> tuple[Data, dict[str, Data]]:
    if any(
        fields.REGIONS[r["department"]] == region
        or r["year"] > cutoff.year - 2
        or not r["available"]
        or date.fromisoformat(r["available"]) >= cutoff
        for r in train
    ):
        raise ValueError("Fuite de région ou d’année dans l’apprentissage.")
    if any(fields.REGIONS[r["department"]] != region or r["year"] != cutoff.year for r in test):
        raise ValueError("Campagne de test incompatible.")
    years = {r["year"] for r in train}
    audit: Data = dict(
        as_of=cutoff.isoformat(),
        region=region,
        panel=panel,
        train=train,
        test=test,
        models={},
        reason=None,
    )
    forecasts: dict[str, Data] = {}
    if len(train) < dated.MIN_TRAIN or len(years) < 2 or len({r["y"] for r in train}) < 2:
        audit["reason"] = "Historique hors région insuffisant à cette date."
        return audit, forecasts
    frequency = mean(r["y"] for r in train)
    for r in test:
        forecasts[r["department"]] = dict(frequency=frequency)
    for method, keys in PANELS[panel].items():
        predictions, audit["models"][method] = phenology_models._predict(keys, train, test)
        for r, p in zip(test, predictions, strict=True):
            forecasts[r["department"]][method] = p
    return audit, forecasts


def _compare(rows: list[Data], panel: str, *, sensitivity: bool = False) -> Data:
    cases = [r for r in rows if r["forecasts"][panel]["probabilities"] is not None]
    tests = [r for r in cases if r["actual"] is not None]
    positives = sum(r["actual"] for r in tests)
    methods: Data = {}
    for name in ("frequency", *PANELS[panel]):
        predicted = [r["forecasts"][panel]["probabilities"][name] for r in tests]
        if any(not 0 <= p <= 1 for p in predicted):
            raise ValueError("Probabilité hors limites.")
        errors = [(p - r["actual"]) ** 2 for r, p in zip(tests, predicted, strict=True)]
        alerts = [r for r, p in zip(tests, predicted, strict=True) if p >= 0.5]
        tp = sum(r["actual"] for r in alerts)
        brier = fsum(errors) / len(errors) if errors else None
        gain = (
            None
            if brier is None
            else (0.0 if name == "frequency" else methods["frequency"]["brier"] - brier)
        )
        methods[name] = dict(
            brier=brier,
            tp=tp,
            fp=len(alerts) - tp,
            fn=positives - tp,
            gain_vs_frequency=gain,
            gain_range=None,
        )
    if sensitivity:
        years = sorted({r["year"] for r in tests})
        if len(years) > 1:
            excluded = [_compare([r for r in tests if r["year"] != y], panel) for y in years]
            for name, stats in methods.items():
                gains = [s["methods"][name]["gain_vs_frequency"] for s in excluded]
                stats["gain_range"] = [min(gains), max(gains)]
    return dict(
        n=len(tests), predicted=len(cases), total=len(rows), positives=positives, methods=methods
    )


def replay(
    crop: harvest.Crop,
    sites: list[Data],
    snapshot: harvest.Snapshot,
    versions: Data,
    *,
    strict: bool = False,
) -> tuple[Data, list[Data]]:
    """Construct the two panels independently. Test labels enter only after all forecasts."""
    records = {(r.department, r.year): r for r in snapshot.records if r.crop == crop}
    result: dict[str, Data] = {}
    for s in sites:
        code = s["code"]
        if code in result or s["region"] != fields.REGIONS[code]:
            raise ValueError("Site répété ou mauvaise région.")
        if [r["year"] for r in s["seasons"]] != list(range(dated.START, YEARS[-1] + 1)):
            raise ValueError("Historique du site incomplet.")
        result[code] = s | dict(seasons=[])
    audit = []
    for year in YEARS:
        cutoff = date(year, 7, 1)
        history = []
        for s in sites:
            code = s["code"]
            current = project(s["seasons"][year - dated.START], cutoff)
            current["forecasts"] = {}
            result[code]["seasons"].append(current)
            if crop != "wine":
                continue
            for season in s["seasons"]:
                y = season["year"]
                if y > year - 2 or (code, y) not in records:
                    continue
                target = dated.label(records[code, y], records, versions, cutoff)
                if target:
                    history.append((code, project(season, cutoff), target))
        for panel in PANELS:
            candidates = []
            for code, m, target in history:
                x, reason = features(m, panel, strict)
                if not reason:
                    candidates.append(
                        dict(
                            department=code,
                            year=m["year"],
                            available=target["available"],
                            y=target["actual"],
                            x=x,
                        )
                    )
            tests: dict[str, list[Data]] = {}
            for code, site in result.items():
                current = site["seasons"][-1]
                x, reason = features(current, panel, strict)
                if crop != "wine":
                    reason = (
                        "Rendements Agreste révisés après l’échéance. "
                        "Seule la vigne dispose de modèles datés."
                    )
                current["forecasts"][panel] = dict(
                    reason=reason, probabilities=None, train_n=0, last_year=None
                )
                if reason is None:
                    tests.setdefault(site["region"], []).append(
                        dict(department=code, year=year, x=x)
                    )
            for region, batch in tests.items():
                train = [r for r in candidates if fields.REGIONS[r["department"]] != region]
                fold, probs = _fit(panel, cutoff, region, train, batch)
                audit.append(fold)
                for case in batch:
                    code = case["department"]
                    forecast = result[code]["seasons"][-1]["forecasts"][panel]
                    forecast.update(
                        reason=fold["reason"],
                        probabilities=probs.get(code),
                        train_n=len(train),
                        last_year=max((r["year"] for r in train), default=None),
                    )
    rows = []
    for code, site in result.items():
        for r in site["seasons"]:
            observed = records.get((code, r["year"]))
            outcome = dated.label(observed, records, versions, None) if observed else None
            r.update(
                actual=outcome["actual"] if outcome else None,
                change_pct=outcome["change_pct"] if outcome else None,
            )
            rows.append(r)
    return dict(
        sites=list(result.values()),
        summary={p: _compare(rows, p, sensitivity=True) for p in PANELS},
        annual={
            str(y): {p: _compare([r for r in rows if r["year"] == y], p) for p in PANELS}
            for y in YEARS
        },
    ), audit
