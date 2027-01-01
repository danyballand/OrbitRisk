"""Fair comparisons of the same imagery with and without annual crop masks."""

from datetime import date
from math import fsum, isfinite
from typing import Any

from orbitrisk.catalog import harvest
from orbitrisk.timeseries import alert_models, backtest, phenology_models, training
from orbitrisk.timeseries.reliability_models import REGION_NAMES

Data = dict[str, Any]
Key = tuple[str, int]
YEARS = (2022, 2023, 2024, 2025)
MONTHS = (3, 4, 5, 6)
WEATHER = [k for k, _, _ in training.COLUMNS["weather"]]
METHODS = {
    "weather": WEATHER,
    "modis": WEATHER + ["ndvi", "ndvi_delta"],
    "zone": WEATHER + ["zone_ndvi", "zone_ndmi"],
    "crop": WEATHER + ["crop_ndvi", "crop_ndmi"],
}
REGIONS = {code: region for region, codes in backtest.REGIONS.items() for code in codes}


def paired_month(shots: list[Data]) -> Data:
    """Reject unpaired observations on both sides, even if each has usable dates."""
    if sorted(s["half"] for s in shots) != [1, 2]:
        raise ValueError("Il faut les deux créneaux, même en cas de lacune.")
    matched = []
    for shot in shots:
        if shot["paired"] != all(shot[key]["status"] == "ok" for key in ("zone", "crop")):
            raise ValueError("Qualité des observations incohérente.")
        if shot["paired"]:
            for key in ("zone", "crop"):
                if any(not -1 <= shot[key][i] <= 1 for i in ("ndvi", "ndmi")):
                    raise ValueError("Indice satellite invalide.")
            matched.append(shot)
    result: Data = {"count": len(matched)}
    for scope in ("zone", "crop"):
        result[scope] = {
            index: round(fsum(s[scope][index] for s in matched) / len(matched), 6)
            if matched
            else None
            for index in ("ndvi", "ndmi")
        }
    return result


def _cases(sites: list[Data], observed: int) -> dict[Key, Data]:
    cases = {}
    for site in sites:
        code = site["code"]
        if REGIONS[code] != site["region"]:
            raise ValueError("Département et région incompatibles.")
        for season in site["seasons"]:
            year = season["year"]
            months = [m for m in season["months"] if m["month"] == observed]
            if (code, year) in cases or len(months) != 1:
                raise ValueError("Site ou mois de culture manquant ou dupliqué.")
            m = months[0]
            for shot in m["shots"]:
                if shot["date"] is None:
                    if (
                        shot["scene_id"]
                        or shot["paired"]
                        or any(shot[k]["status"] != "missing" for k in ("zone", "crop"))
                    ):
                        raise ValueError("Mesure sans date d’acquisition.")
                    continue
                d = date.fromisoformat(shot["date"])
                if not shot["scene_id"] or (d.year, d.month, 1 if d.day <= 15 else 2) != (
                    year,
                    observed,
                    shot["half"],
                ):
                    raise ValueError("Acquisition Sentinel-2 hors de la quinzaine prévue.")
            paired = paired_month(m["shots"])
            if any(m[k] != v for k, v in paired.items()):
                raise ValueError("La mesure mensuelle ne porte pas sur les mêmes dates.")
            m.update(forecast=None, reason=None)
            if year not in YEARS:
                m["reason"] = "Campagne réservée à l’apprentissage."
            elif not m["count"]:
                m["reason"] = "Aucune paire de mesures admissible ce mois."
            else:
                m["reason"] = "Récolte, référence ou données d’environnement incomplètes."
            cases[code, year] = m
    return cases


def _fit(
    options: backtest.Options,
    rows: list[Data],
    ids: set[str],
    region: str,
    year: int,
    month: int,
    cases: dict[Key, Data],
) -> Data:
    held = set(backtest.REGIONS[region])
    train, audit = backtest._fit_rows(options, rows, ids, held, year, month)
    test = [r for r in rows if r["year"] == year and r["department"] in held and r["id"] in ids]
    audit.update(
        region=region,
        train_years=sorted({r["year"] for r in train}),
        train_departments=sorted({r["department"] for r in train}),
        train_positives=sum(r["y"] for r in train),
        train_sha256=alert_models._digest(train),
        test_departments=[r["department"] for r in test],
        test_n=len(test),
        models={},
        error=None,
    )
    if not test:
        audit["error"] = "Aucun cas test comparable."
        return audit
    if held.intersection(audit["train_departments"]) or any(
        y > year - 2 for y in audit["train_years"]
    ):
        raise ValueError("Contamination temporelle ou géographique de l’apprentissage.")
    if len(train) < alert_models.MIN_TRAIN or len(audit["train_years"]) < 2:
        audit["error"] = "Moins de dix cas ou de deux campagnes d’apprentissage hors région."
    elif len({r["y"] for r in train}) != 2:
        audit["error"] = "Une seule classe de rendement en apprentissage hors région."
    if audit["error"]:
        for r in test:
            cases[r["department"], year]["reason"] = audit["error"]
        return audit
    scores = {}
    for method, keys in METHODS.items():
        scores[method], audit["models"][method] = phenology_models._predict(keys, train, test)
    for i, r in enumerate(test):
        obs = cases[r["department"], year]
        pred = {k: values[i] for k, values in scores.items()}
        obs["reason"] = None
        obs["forecast"] = dict(
            year=year,
            month=month,
            department=r["department"],
            region=region,
            as_of=r["as_of"],
            observed_through=r["observed_through"],
            train_n=len(train),
            last_year=audit["last_year"],
            frequency=audit["train_positives"] / len(train),
            predictions=pred,
            x=r["x"],
            actual=r["y"],
            change_pct=r["outcomes"]["change_pct"],
        )
    return audit


def scores(rows: list[Data]) -> Data:
    n = len(rows)
    positives = sum(r["actual"] for r in rows)
    methods: dict[str, Data] = {}
    for method in METHODS:
        predicted = [r["predictions"][method] for r in rows]
        if any(not isfinite(p) or not 0 <= p <= 1 for p in predicted):
            raise ValueError("Score de risque hors limites.")
        errors = [(p - r["actual"]) ** 2 for r, p in zip(rows, predicted, strict=True)]
        alerts = [r for r, p in zip(rows, predicted, strict=True) if p >= 0.5]
        tp = sum(r["actual"] for r in alerts)
        methods[method] = dict(
            brier=fsum(errors) / n if n else None, tp=tp, fp=len(alerts) - tp, fn=positives - tp
        )
    return dict(
        n=n,
        positives=positives,
        methods=methods,
        frequency_brier=fsum((r["frequency"] - r["actual"]) ** 2 for r in rows) / n if n else None,
        gain=methods["zone"]["brier"] - methods["crop"]["brier"] if n else None,
    )


def evaluate(crop: harvest.Crop, sites: list[Data]) -> tuple[list[Data], list[Data]]:
    """Reuse each season's mask only for the corresponding crop, year and grid."""
    summaries = []
    folds = []
    options = backtest.Options(crop=crop, target="drop_10", features="satellite", lag=2)
    for observed in MONTHS:
        month = observed + 2
        cases = _cases(sites, observed)
        rows = training.build(options.snapshot(month, 2019))["rows"]
        alert_models._notices(rows, month)
        ids = set()
        for row in rows:
            m = cases.get((row["department"], row["year"]))
            if not row["eligible"] or not m or not m["count"]:
                continue
            for scope in ("zone", "crop"):
                row["x"].update({f"{scope}_{k}": m[scope][k] for k in ("ndvi", "ndmi")})
            ids.add(row["id"])
        for year in YEARS:
            for region in sorted({s["region"] for s in sites}):
                folds.append(_fit(options, rows, ids, region, year, month, cases))
        test = [m["forecast"] for m in cases.values() if m["forecast"] is not None]
        summaries.append(
            dict(
                month=month,
                scores=scores(test),
                annual={str(y): scores([r for r in test if r["year"] == y]) for y in YEARS},
                without_year={str(y): scores([r for r in test if r["year"] != y]) for y in YEARS},
                regional={
                    code: scores([r for r in test if r["region"] == code]) for code in REGION_NAMES
                },
            )
        )
    return summaries, folds
