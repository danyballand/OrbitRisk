"""Paired spring images over a fixed vineyard footprint. The RPG experiment is retrospective."""

from datetime import date
from math import fsum
from statistics import mean
from typing import Any

from orbitrisk.timeseries import coverage, dated, local_climate, spring

Data = dict[str, Any]
SCOPES = ("zone", "vineyard")
MODELS = local_climate.MODELS | {
    scope: [
        *local_climate.MODELS["both"],
        *(scope + "_" + k for k in (*spring.MAY, *spring.SLOPES)),
    ]
    for scope in SCOPES
}
PANELS = {"weather": local_climate.MODELS, "vineyard": MODELS}


def _shot(s: Data, year: int, month: int, cutoff: date) -> Data:
    meta = {k: s[k] for k in ("date", "half", "available", "scene_id", "url")}
    visible = False
    reason = None
    if not s["date"]:
        if s["scene_id"] or s["available"]:
            raise ValueError("Édition sans date d’acquisition.")
        reason = "Aucune image dans ce créneau."
    else:
        d = date.fromisoformat(s["date"])
        if (d.year, d.month, 1 if d.day <= 15 else 2) != (year, month, s["half"]) or not s[
            "scene_id"
        ]:
            raise ValueError("Scène hors de la quinzaine prévue.")
        visible = dated.known(s["available"], d, cutoff)
        if not visible:
            reason = "Édition satellite inconnue ou trop tardive au 1er juillet."
        elif s["vineyard"]["status"] == "sparse":
            reason = "Moins de 25 cellules de vigne exploitables."
        elif any(s[scope]["status"] != "ok" for scope in SCOPES):
            reason = "Couverture insuffisante pour comparer les deux surfaces."
        elif any(not -1 <= s[scope][k] <= 1 for scope in SCOPES for k in spring.MAY):
            raise ValueError("Indice satellite hors limites.")
    for scope in SCOPES:
        meta[scope] = {
            k: s[scope][k] if visible else None
            for k in ("coverage_pct", "valid_pixels", "ndvi", "ndmi")
        }
    return meta | dict(
        visible=visible,
        paired=reason is None,
        reason=reason,
        key=s["key"] if visible else None,
        sha256=s["sha256"] if visible else None,
    )


def project(record: Data, cutoff: date) -> Data:
    """Hold the mask and dates constant. Current declarations are added only after fitting."""
    year = record["year"]
    if year > cutoff.year or (cutoff.month, cutoff.day) != (7, 1):
        raise ValueError("Échéance incompatible.")
    if [m["month"] for m in record["months"]] != list(spring.MONTHS):
        raise ValueError("Calendrier de printemps incomplet.")
    months = []
    for m in record["months"]:
        if [o["half"] for o in m["shots"]] != [1, 2]:
            raise ValueError("Quinzaines manquantes ou dupliquées.")
        shots = [_shot(s, year, m["month"], cutoff) for s in m["shots"]]
        good = [s for s in shots if s["paired"]]
        row: Data = dict(
            month=m["month"],
            count=len(good),
            shots=shots,
            day=mean(date.fromisoformat(s["date"]).timetuple().tm_yday for s in good)
            if good
            else None,
        )
        for scope in SCOPES:
            row[scope] = {k: mean(s[scope][k] for s in good) if good else None for k in spring.MAY}
        months.append(row)
    result = {k: record[k] for k in ("pixels", "mask_key", "mask_sha256", "crs", "transform")}
    for scope in SCOPES:
        series = [dict(month=r["month"], day=r["day"], **r[scope]) for r in months if r["count"]]
        result[scope] = {k + "_slope": spring._slope(series, k) for k in spring.MAY}
    return result | dict(months=months)


def _missing(view: Data | None) -> str | None:
    if view is None:
        return "Site sans masque viticole de 2018 dans le pilote."
    if view["pixels"] < 25:
        return "Moins de 25 cellules dans le masque viticole de 2018."
    if not view["months"][-1]["count"]:
        return "Aucune comparaison exploitable en mai avant l’échéance."
    if view["zone"]["ndvi_slope"] is None:
        return "Aucune comparaison exploitable en mars ou en avril."
    return None


def _sample(sample: Data, view: Data) -> Data:
    dates = [s for m in view["months"] for s in m["shots"] if s["paired"]]
    x = sample["x"].copy()
    for scope in SCOPES:
        for k, v in (view["months"][-1][scope] | view[scope]).items():
            x[scope + "_" + k] = v
    return sample | dict(
        x=x,
        available=max(sample["available"], *(s["available"] for s in dates)),
        scene_ids=[s["scene_id"] for s in dates],
        mask_sha256=view["mask_sha256"],
    )


def scores(rows: list[Data], panel: str, *, sensitivity: bool = False) -> Data:
    cohort = [r for r in rows if panel == "weather" or r["imagery"] is not None]
    pairs = [(r, r["forecasts"][panel]["probabilities"]) for r in cohort]
    issued = [(r, p) for r, p in pairs if p is not None]
    tests = [(r, p) for r, p in issued if r["actual"] is not None]
    positives = sum(r["actual"] for r, _ in tests)
    methods: Data = {}
    for name in ("frequency", *PANELS[panel]):
        if any(not 0 <= p[name] <= 1 for _, p in issued):
            raise ValueError("Probabilité hors limites.")
        errors = [(p[name] - r["actual"]) ** 2 for r, p in tests]
        brier = fsum(errors) / len(errors) if errors else None
        alerts = [r for r, p in tests if p[name] >= 0.5]
        tp = sum(r["actual"] for r in alerts)
        methods[name] = dict(
            brier=brier,
            tp=tp,
            fp=len(alerts) - tp,
            fn=positives - tp,
            unverified_alerts=sum(r["actual"] is None and p[name] >= 0.5 for r, p in issued),
            gain_vs_frequency=None
            if not tests
            else (0.0 if name == "frequency" else methods["frequency"]["brier"] - brier),
            gain_range=None,
        )
    if sensitivity:
        years = sorted({r["year"] for r, _ in tests})
        if len(years) > 1:
            omitted = [scores([r for r, _ in tests if r["year"] != y], panel) for y in years]
            for name, m in methods.items():
                gains = [s["methods"][name]["gain_vs_frequency"] for s in omitted]
                m["gain_range"] = [min(gains), max(gains)]
    return dict(
        total=len(cohort), predicted=len(issued), n=len(tests), positives=positives, methods=methods
    )


def compare(
    sites: list[Data], land: dict[str, Data], climate_rows: list[Data], weather_folds: list[Data]
) -> tuple[Data, list[Data]]:
    """Restrict dated weather folds to paired imagery. Never use a test yield to select a case."""
    by_code: dict[str, Data] = {s["code"]: s | dict(seasons=[]) for s in sites}
    cases: dict[tuple[str, int], Data] = {}
    forecasts: dict[tuple[str, int], Data] = {}
    for r in climate_rows:
        code, year = r["department"], r["year"]
        record = land.get(f"{code}-{year}")
        view = project(record, date(year, 7, 1)) if record else None
        if by_code[code]["vineyard"] != (view is not None) or r["as_of"] != f"{year}-07-01":
            raise ValueError("Emprise ou date de prévision manquante.")
        base = {k: r[k] for k in ("train_n", "last_year", "reason", "probabilities")}
        forecasts[code, year] = dict(
            department=code,
            year=year,
            train_n=0,
            last_year=None,
            probabilities=None,
            reason=_missing(view) or r["reason"],
        )
        row = {
            k: r[k]
            for k in ("department", "year", "as_of", "station", "climate", "area_ha", "area_year")
        }
        row.update(imagery=view, forecasts=dict(weather=base, vineyard=forecasts[code, year]))
        cases[code, year] = row
        by_code[code]["seasons"].append(row)
    audit = []
    for fold in weather_folds:
        cutoff = date.fromisoformat(fold["as_of"])
        batch = []
        test = []
        for r in fold["test"]:
            key = r["department"], r["year"]
            if forecasts[key]["reason"] is None:
                test.append(_sample(r, cases[key]["imagery"]))
                batch.append(forecasts[key])
        if not batch:
            continue
        train = []
        for r in fold["train"]:
            record = land.get(f"{r['department']}-{r['year']}")
            if record:
                view = project(record, cutoff)
                if _missing(view) is None:
                    train.append(_sample(r, view))
        audit.append(
            local_climate._fit(fold["region"], cutoff, train, batch, methods=MODELS, samples=test)
        )
    for r in climate_rows:
        row = cases[r["department"], r["year"]]
        row.update(actual=r["actual"], change_pct=r["change_pct"])
        if row["imagery"]:
            current = land[f"{r['department']}-{r['year']}"]
            row["imagery"].update(
                {
                    k: current[k]
                    for k in (
                        "current_pixels",
                        "intersection_pixels",
                        "current_mask_key",
                        "current_sha256",
                    )
                }
            )
            if (
                not row["forecasts"]["vineyard"]["probabilities"]
                and not row["forecasts"]["vineyard"]["reason"]
            ):
                raise ValueError("Prévision manquante sans motif d’exclusion.")
    rows = list(cases.values())
    return dict(
        sites=list(by_code.values()),
        summary={p: scores(rows, p, sensitivity=True) for p in PANELS},
        annual={
            str(y): {p: scores([r for r in rows if r["year"] == y], p) for p in PANELS}
            for y in coverage.YEARS
        },
    ), audit
