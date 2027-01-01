"""Reissue four vineyard forecasts using only observations visible at each cutoff."""

from datetime import date
from math import fsum
from statistics import mean
from typing import Any

from orbitrisk.catalog import season_metrics
from orbitrisk.timeseries import coverage, dated, local_climate, spring
from orbitrisk.timeseries.wine_calendar import HORIZONS

Data = dict[str, Any]
PANELS = {"weather": ("frequency", "weather"), "satellite": ("frequency", "weather", "vines")}
THRESHOLD = 0.5
LAG = 2


def project(record: Data, cutoff: date) -> Data:
    """Truncate the observation calendar *before* selecting images or deriving features."""
    year = record["year"]
    windows = record["windows"]
    if (
        year > cutoff.year
        or cutoff.day != 1
        or cutoff.month not in HORIZONS
        or record["mask_year"] != year - LAG
        or [w["position"] for w in windows] != [0, 1, 2]
    ):
        raise ValueError("Campagne, millésime RPG ou fenêtres incompatibles.")
    months = []
    for m in range(3, cutoff.month - 1):
        good = []
        visible = 0
        for w in windows:
            seen = set()
            for shot in w["shots"]:
                if shot["month"] != m:
                    continue
                if shot["position"] != w["position"]:
                    raise ValueError("Position de la prise de vue incompatible.")
                day = date.fromisoformat(shot["date"])
                if (day.year, day.month, 1 if day.day <= 15 else 2) != (
                    year,
                    m,
                    shot["half"],
                ) or shot["half"] in seen:
                    raise ValueError("Quinzaine incompatible ou dupliquée.")
                seen.add(shot["half"])
                if not dated.known(shot["available"], day, cutoff):
                    continue
                visible += 1
                if shot["status"] != "ok":
                    continue
                if any(not -1 <= shot[k] <= 1 for k in dated.INDICES):
                    raise ValueError("Indice satellite hors limites.")
                good.append(shot)
        # One vote per usable window and date. The illustrative scene never defines the mean.
        preview: Data = max(good, key=lambda s: s["valid_pixels"], default={})
        months.append(
            dict(
                month=m,
                shots=len(good),
                visible=visible,
                windows=len({s["position"] for s in good}),
                available=max((s["available"] for s in good), default=None),
                **{k: mean(s[k] for s in good) if good else None for k in dated.INDICES},
                **{k: preview.get(k) for k in ("key", "sha256", "date", "position", "transform")},
            )
        )
    return dict(
        mask_year=record["mask_year"],
        windows=sum(w["pixels"] > 0 for w in windows),
        eligible_windows=sum(w["pixels"] >= season_metrics.MIN_VALID for w in windows),
        pixels=sum(w["pixels"] for w in windows),
        parcels=sum(w["parcels"] for w in windows),
        months=months,
    )


def _missing(view: Data | None) -> str | None:
    if view is None or not view["windows"]:
        return "Aucune cellule de vigne dans les fenêtres étudiées à N−2."
    if not view["eligible_windows"]:
        return "Moins de 25 cellules de vigne par fenêtre à N−2."
    if not view["months"][-1]["visible"]:
        return "Aucune image admissible du dernier mois à cette date."
    if not view["months"][-1]["shots"]:
        return "Aucune fenêtre du dernier mois avec 25 cellules claires et 60 % de couverture."
    return None


def _sample(sample: Data, view: Data) -> Data:
    used = [m for m in view["months"] if m["shots"]]
    if not used or not view["months"][-1]["shots"]:
        raise ValueError("Le dernier mois est obligatoire.")
    x = dict(sample["x"])
    for k in dated.INDICES:
        x[k] = used[-1][k]
        if len(view["months"]) > 1:
            x["mean_" + k] = mean(m[k] for m in used)
    return sample | dict(
        x=x,
        mask_year=view["mask_year"],
        months=[m["month"] for m in used],
        available=max(sample["available"], *(m["available"] for m in used)),
    )


def _fit(
    land: dict[str, Data], issues: dict[tuple[str, int, int], Data], fold: Data
) -> Data | None:
    cutoff = date.fromisoformat(fold["as_of"])
    h = cutoff.month
    test = []
    batch = []
    for r in fold["test"]:
        issue = issues[r["department"], r["year"], h]
        if not issue["satellite"]["reason"]:
            test.append(_sample(r, issue["imagery"]))
            batch.append(issue["satellite"])
    if not test:
        return None
    train = []
    for r in fold["train"]:
        record = land.get(f"{r['department']}-{r['year']}")
        if record:
            view = project(record, cutoff)
            if not _missing(view):
                train.append(_sample(r, view))
    indices = list(dated.INDICES)
    if h > HORIZONS[0]:
        indices.extend("mean_" + k for k in dated.INDICES)
    methods = {"weather": spring.WEATHER, "vines": [*spring.WEATHER, *indices]}
    return local_climate._fit(
        fold["region"], cutoff, train, batch, methods=methods, samples=test
    ) | dict(horizon=h)


def _scores(cases: list[Data], panel: str, i: int) -> Data:
    issued = [r for r in cases if r["issues"][i][panel]["probabilities"] is not None]
    verified = [r for r in issued if r["actual"] is not None]
    positives = sum(r["actual"] for r in verified)
    methods: Data = {}
    for name in PANELS[panel]:

        def probability(row: Data, key: str = name) -> float:
            p = float(row["issues"][i][panel]["probabilities"][key])
            if not 0 <= p <= 1:
                raise ValueError("Probabilité hors limites.")
            return p

        errors = [(probability(r) - r["actual"]) ** 2 for r in verified]
        alerts = [r for r in verified if probability(r) >= THRESHOLD]
        tp = sum(r["actual"] for r in alerts)
        methods[name] = dict(
            brier=fsum(errors) / len(errors) if errors else None,
            tp=tp,
            fp=len(alerts) - tp,
            fn=positives - tp,
            unverified_alerts=sum(
                r["actual"] is None and probability(r) >= THRESHOLD for r in issued
            ),
        )
    return dict(
        total=len(cases),
        predicted=len(issued),
        n=len(verified),
        positives=positives,
        methods=methods,
    )


def summary(cases: list[Data], panel: str) -> list[Data]:
    """The common cohort is a post-hoc scoring filter. It must never enter fitting."""
    if any([i["horizon"] for i in r["issues"]] != list(HORIZONS) for r in cases):
        raise ValueError("Échéances incomplètes ou désordonnées.")
    common = [
        r
        for r in cases
        if r["actual"] is not None
        and all(i[panel]["probabilities"] is not None for i in r["issues"])
    ]
    result = []
    pending = list(common)
    for i, h in enumerate(HORIZONS):
        method = PANELS[panel][-1]
        new = [r for r in pending if r["issues"][i][panel]["probabilities"][method] >= THRESHOLD]
        pending = [r for r in pending if r["issues"][i][panel]["probabilities"][method] < THRESHOLD]
        hits = sum(r["actual"] for r in new)
        result.append(
            dict(
                horizon=h,
                all=_scores(cases, panel, i),
                common=_scores(common, panel, i),
                first_tp=hits,
                first_fp=len(new) - hits,
            )
        )
    return result


def compare(
    sites: list[Data], land: dict[str, Data], weather_rows: list[Data], folds: list[Data]
) -> tuple[Data, list[Data]]:
    issues: dict[tuple[str, int, int], Data] = {}
    if any(key != f"{r['department']}-{r['year']}" for key, r in land.items()):
        raise ValueError("Site ou année de vigne incompatibles.")
    for r in weather_rows:
        code, y, h = r["department"], r["year"], r["horizon"]
        if (code, y, h) in issues or r["as_of"] != date(y, h, 1).isoformat():
            raise ValueError("Prévision dupliquée ou mal datée.")
        record = land.get(f"{code}-{y}")
        view = project(record, date(y, h, 1)) if record else None
        weather = {k: r[k] for k in ("probabilities", "train_n", "last_year", "reason")}
        satellite = dict(
            department=code,
            year=y,
            probabilities=None,
            train_n=0,
            last_year=None,
            reason=_missing(view) or r["reason"],
        )
        issues[code, y, h] = {
            k: r[k]
            for k in (
                "horizon",
                "as_of",
                "features",
                "available",
                "area_ha",
                "area_year",
                "rain_coverage_pct",
            )
        } | dict(weather=weather, satellite=satellite, imagery=view)
    audits = [a for f in folds if (a := _fit(land, issues, f)) is not None]
    # Outcomes are joined after every forecast at every date has been frozen.
    outcomes: dict[tuple[str, int], Data] = {}
    for r in weather_rows:
        outcome = {k: r[k] for k in ("actual", "change_pct")}
        if outcomes.setdefault((r["department"], r["year"]), outcome) != outcome:
            raise ValueError("Rendements de contrôle incompatibles.")
    result: list[Data] = []
    for site in sites:
        code = site["code"]
        seasons = []
        for y in coverage.YEARS:
            series = [issues[code, y, h] for h in HORIZONS]
            for issue in series:
                if any(
                    (issue[p]["probabilities"] is None) == (issue[p]["reason"] is None)
                    for p in PANELS
                ):
                    raise ValueError("Abstention sans motif ou prévision incohérente.")
            seasons.append(dict(year=y, issues=series, **outcomes[code, y]))
        vineyard = any(
            r["issues"][0]["imagery"] and r["issues"][0]["imagery"]["eligible_windows"]
            for r in seasons
        )
        result.append(site | dict(vineyard=vineyard, seasons=seasons))
    stats = {
        p: summary([r for s in result if p == "weather" or s["vineyard"] for r in s["seasons"]], p)
        for p in PANELS
    }
    return dict(sites=result, summary=stats), audits


def _matched_view(record: Data, cutoff: date) -> Data:
    """Compare only central shots valid under BOTH footprints on exactly the same dates."""
    central, *others = record["windows"]
    shots = [
        s
        for s in central["shots"]
        if s["month"] <= cutoff.month - 2
        and dated.known(s["available"], date.fromisoformat(s["date"]), cutoff)
        and s["status"] == s["fixed"]["status"] == "ok"
    ]
    windows = [central | dict(shots=shots), *(w | dict(shots=[]) for w in others)]
    view = project(record | dict(windows=windows), cutoff)
    for m in view["months"]:
        if m["shots"]:
            for index in dated.INDICES:
                m["fixed_" + index] = mean(
                    s["fixed"][index] for s in shots if s["month"] == m["month"]
                )
    return view


def matched_masks(
    land: dict[str, Data], folds: list[Data], rows: list[Data]
) -> tuple[list[Data], list[Data]]:
    """Retrospective control disentangling the footprint from the change in coverage."""
    predictions = []
    logs = []
    for fold in folds:
        cutoff = date.fromisoformat(fold["as_of"])
        h = cutoff.month
        samples: dict[str, list[Data]] = {"train": [], "test": []}
        for group in samples:
            for r in fold[group]:
                record = land.get(f"{r['department']}-{r['year']}")
                if not record or not record["windows"][0]["shots"]:
                    continue
                view = _matched_view(record, cutoff)
                if _missing(view):
                    continue
                sample = _sample(r, view)
                used = [m for m in view["months"] if m["shots"]]
                for index in dated.INDICES:
                    key = "fixed_" + index
                    sample["x"][key] = used[-1][key]
                    if h > HORIZONS[0]:
                        sample["x"]["mean_" + key] = mean(m[key] for m in used)
                samples[group].append(sample)
        if not samples["test"]:
            continue
        batch = [
            dict(
                department=r["department"],
                year=r["year"],
                horizon=h,
                as_of=fold["as_of"],
                probabilities=None,
                reason=None,
            )
            for r in samples["test"]
        ]
        methods = {"weather": spring.WEATHER}
        for scope, prefix in (("fixed", "fixed_"), ("lagged", "")):
            indices = [prefix + k for k in dated.INDICES]
            averages = ["mean_" + k for k in indices] if h > HORIZONS[0] else []
            methods[scope] = [*spring.WEATHER, *indices, *averages]
        logs.append(
            local_climate._fit(
                fold["region"],
                cutoff,
                samples["train"],
                batch,
                methods=methods,
                samples=samples["test"],
            )
        )
        predictions.extend(batch)
    outcomes = {(r["department"], r["year"]): r["actual"] for r in rows}
    return [r | dict(actual=outcomes[r["department"], r["year"]]) for r in predictions], logs
