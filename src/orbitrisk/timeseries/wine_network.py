"""One July forecast per vineyard department and season, with matched weather controls."""

from collections.abc import Callable
from statistics import fmean
from typing import Any

from orbitrisk.timeseries import wine_fusion, wine_risks

Data = dict[str, Any]
Trial = wine_risks.Trial
HORIZON = 7
YEARS = tuple(range(2018, 2026))
SCOPES = ("all", "initial", "new")
MODELS = {
    p: {"frequency": [], "multi": wine_fusion.MULTI, "satellite": wine_fusion.MULTI + additions}
    for p, additions in (
        ("dated", wine_fusion.SENTINEL),
        ("retrospective", wine_fusion.SENTINEL),
        ("modis", wine_fusion.MODIS),
    )
}
OUTSIDE = "Département en dehors du réseau viticole étudié."
EARLY = "L’édition utilisée pour localiser les stations date de décembre 2020."


def replay(
    folds: list[Data],
    prepare: Callable[[Data], tuple[dict[str, list[Data]], set[str]]],
    signals: wine_fusion.Signals,
) -> tuple[dict[Trial, Data], list[Data]]:
    """Freeze the predictions before joining any final production figures."""
    pending: dict[Trial, Data] = {}
    fits = []
    seen = set()
    for i, fold in enumerate(folds):
        group = fold["as_of"], fold["region"]
        if group in seen or fold["horizon"] != HORIZON:
            raise ValueError("Échéance dupliquée ou distincte du 1er juillet.")
        seen.add(group)
        accepted, excluded = prepare(fold)
        for panel, methods in MODELS.items():
            # No publishable results before 2021. Sentinel starts in 2018 and
            # two complete training seasons through N−2 are required even ex post.
            if panel != "modis" and fold["as_of"] < "2021-01-01":
                continue
            predictions, audit = wine_fusion.fit(panel, fold, accepted, signals, methods=methods)
            for key, result in predictions.items():
                target = pending.setdefault(key, {})
                if panel in target:
                    raise ValueError("Prévision répétée.")
                target[panel] = result
            fits.append(audit | dict(fold=i, excluded_stations=sorted(excluded)))
    return pending, fits


def join(
    reference: Data,
    results: dict[Trial, Data],
    locations: dict[str, Data],
    display: Callable[[str, int], Data],
) -> list[Data]:
    pending = results.copy()
    sites = []
    for site in reference["sites"]:
        code = site["code"]
        location = locations.get(code)
        seasons = []
        if [r["year"] for r in site["seasons"]] != list(YEARS):
            raise ValueError("Série annuelle incomplète.")
        for season in site["seasons"]:
            year = season["year"]
            (issue,) = season["issues"]
            if issue["as_of"] != f"{year}-07-01":
                raise ValueError("Date de prévision incompatible.")
            obs = display(code, year) if location else {}
            panels = pending.pop((code, year, HORIZON), {})
            for panel in MODELS:
                if panel not in panels:
                    reason = issue["reason"]
                    if year < 2021 and panel != "modis":
                        reason = (
                            EARLY
                            if panel == "dated"
                            else "Deux campagnes antérieures à l’année précédente sont requises."
                        )
                    if location and not reason:
                        raise ValueError(f"Prévision absente sans motif pour {code}-{year}.")
                    panels[panel] = dict(
                        reason=reason, probabilities=None, train_n=0, last_year=None
                    )
                result = panels[panel]
                if not location:
                    if result["probabilities"] is not None:
                        raise ValueError("Estimation hors réseau.")
                    result["reason"] = OUTSIDE
                result["sentinel"] = None if panel == "modis" else obs.get(panel)
                if result["probabilities"] and not obs.get(panel):
                    raise ValueError("Prévision sans mesure satellite.")
            seasons.append(
                dict(
                    year=year,
                    actual=season["actual"],
                    change_pct=season["change_pct"],
                    as_of=issue["as_of"],
                    weather_available=issue["weather_available"],
                    modis=obs.get("modis"),
                    panels=panels,
                )
            )
        sites.append(
            {k: v for k, v in site.items() if k != "seasons"}
            | dict(
                group=location["group"] if location else None,
                location=location["name"] if location else None,
                vineyard=bool(location),
                seasons=seasons,
            )
        )
    if pending:
        raise ValueError("Prévisions sans récolte de référence.")
    return sites


def rows(sites: list[Data], panel: str) -> list[Data]:
    return [
        dict(
            department=s["code"],
            region=s["region"],
            station=s["station"],
            group=s["group"],
            location=s["location"],
            panel=panel,
            horizon=HORIZON,
            **{k: v for k, v in r.items() if k not in ("panels", "modis")},
            modis=r["modis"] if panel == "modis" else None,
            **r["panels"][panel],
        )
        for s in sites
        if s["group"]
        for r in s["seasons"]
    ]


def score(roster: list[Data]) -> Data:
    counts = wine_risks.score(roster, MODELS["dated"])
    return counts | dict(
        total=len(roster),
        observed=sum(r.get("sentinel") is not None or r.get("modis") is not None for r in roster),
    )


def _scores(roster: list[Data]) -> Data:
    return {
        group: score([r for r in roster if group == "all" or r["group"] == group])
        for group in SCOPES
    }


def _comparison(roster: list[Data], original: list[Data]) -> Data:
    """The earlier forecasts are frozen. Compare retraining on the intersection only."""
    baseline = []
    now, then = [], []
    current = {(r["department"], r["year"]): r for r in roster if r["group"] == "initial"}
    for r in original:
        if r["horizon"] != HORIZON:
            continue
        row = current[r["department"], r["year"]]
        if (row["actual"], row["change_pct"]) != (r["actual"], r["change_pct"]):
            raise ValueError("La récolte de référence a changé.")
        if r["sentinel"] != row["sentinel"]:
            raise ValueError("Les observations des sites d’origine ont changé.")
        p = r["probabilities"]
        sample = r | dict(
            probabilities=(
                dict(multi=p["multi"], frequency=p["frequency"], satellite=p["sentinel"])
                if p
                else None
            )
        )
        baseline.append(sample)
        if p and row["probabilities"] and row["actual"] is not None:
            now.append(row)
            then.append(sample)
    return dict(
        original=score(baseline), paired=dict(n=len(now), previous=score(then), expanded=score(now))
    )


def sensitivity(panel: str, roster: list[Data]) -> tuple[list[Data], Data]:
    verified = [r for r in roster if r["probabilities"] and r["actual"] is not None]
    stability = []
    for year in sorted({r["year"] for r in verified}):
        rest = score([r for r in verified if r["year"] != year])
        b = rest["brier"]
        stability.append(
            dict(
                panel=panel,
                year=year,
                n=rest["n"],
                gain_vs_multi=b["multi"] - b["satellite"] if rest["n"] else None,
                gain_vs_frequency=b["frequency"] - b["satellite"] if rest["n"] else None,
            )
        )
    groups: dict[tuple[str, int], list[Data]] = {}
    for r in verified:
        groups.setdefault((r["station"], r["year"]), []).append(r)
    cells = [score(group)["brier"] for group in groups.values()]
    return stability, dict(
        station_years=len(cells),
        brier={k: fmean(c[k] for c in cells) if cells else None for k in MODELS[panel]},
    )


def evaluate(sites: list[Data], original: list[Data]) -> Data:
    summary, annual, balanced = {}, {}, {}
    stability = []
    for panel in MODELS:
        roster = rows(sites, panel)
        summary[panel] = _scores(roster)
        annual[panel] = {str(y): _scores([r for r in roster if r["year"] == y]) for y in YEARS}
        checks, balanced[panel] = sensitivity(panel, roster)
        stability.extend(checks)
    return dict(
        summary=summary,
        annual=annual,
        stability=stability,
        balanced=balanced,
        **_comparison(rows(sites, "dated"), original),
    )
