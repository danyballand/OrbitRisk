"""Choose one candidate, lock it, then use a separate prior season to accept or abstain."""

from datetime import date
from math import fsum, isfinite
from typing import Any

from orbitrisk.timeseries import backtest
from orbitrisk.timeseries.signal_features import PANELS

Data = dict[str, Any]
MIN_YEARS = 2
MIN_CASES = 20
MIN_CLASS = 3
MIN_CHECK = 5
LAG = 2


def candidates(panel: str) -> list[str]:
    """Break exact ties by feature count, then prefer logistic and stable method order."""
    methods = sorted(PANELS[panel], key=lambda k: len(PANELS[panel][k]))
    return [f"{algo}.{k}" for k in methods for algo in ("logit", "forest")]


def _aggregate(groups: list[Data], keys: list[str]) -> Data:
    n = sum(g["n"] for g in groups)
    return dict(
        n=n,
        positives=sum(g["positives"] for g in groups),
        undated=sum(g["n"] for g in groups if g["undated"]),
        brier={key: fsum(g["sse"][key] for g in groups) / n for key in keys} if n else {},
    )


def _rank(groups: list[Data], years: list[int], keys: list[str]) -> tuple[Data, list[Data]]:
    pooled = _aggregate(groups, [*keys, "frequency"])
    if not groups:
        return pooled, []
    annual = [
        _aggregate([g for g in groups if g["year"] == y], [*keys, "frequency"])["brier"]
        for y in years
    ]
    ranking = [
        dict(
            candidate=k,
            brier=pooled["brier"][k],
            gain=pooled["brier"]["frequency"] - pooled["brier"][k],
            wins=sum(scores[k] < scores["frequency"] for scores in annual),
        )
        for k in keys
    ]
    ranking.sort(key=lambda result: result["brier"])
    return pooled, ranking


def _verdict(rank: Data, years: int, winner: Data | None, check: Data) -> tuple[str, str]:
    if not winner or years < MIN_YEARS:
        return "insufficient", "Il faut deux campagnes de classement et une campagne de contrôle."
    if rank["n"] < MIN_CASES or min(rank["positives"], rank["n"] - rank["positives"]) < MIN_CLASS:
        return "insufficient", "Le classement exige 20 cas, dont 3 baisses et 3 non-baisses."
    if check["n"] < MIN_CHECK:
        return "insufficient", "Moins de cinq cas pour vérifier le choix sur la dernière campagne."
    if winner["gain"] <= 0 or 2 * winner["wins"] < years:
        return "weak", "Le gain face à la fréquence historique est nul, négatif ou trop irrégulier."
    if check["brier"][winner["candidate"]] >= check["brier"]["frequency"]:
        return "unconfirmed", "La dernière campagne ne confirme pas le gain du modèle retenu."
    return "issued", "Le modèle devance la fréquence historique au classement et au contrôle."


def decide(history: list[Data], panel: str, region: str, year: int, month: int) -> Data:
    """No forecast from the year being tested is needed to choose or reject a model."""
    cutoff = date(year, month, 1)
    held = set(backtest.REGIONS[region])
    keys = candidates(panel)
    groups = []
    late = 0
    seen = set()
    for fold in history:
        y = fold["year"]
        if y > year - LAG:
            continue
        if (
            fold["month"] != month
            or fold["panel"] != panel
            or fold["region"] != region
            or y in seen
            or held.intersection(fold["train_departments"] + fold["test_departments"])
            or any(t > y - LAG for t in fold["train_years"])
            or (fold["last_year"] is not None and fold["last_year"] > y - LAG)
        ):
            raise ValueError("Échantillon de validation incompatible ou contaminé.")
        seen.add(y)
        expected = 0 if fold["error"] else fold["test_n"]
        if sum(g["n"] for g in fold["groups"]) != expected:
            raise ValueError("Effectif des scores historiques incohérent.")
        for g in fold["groups"]:
            notice = g["available_on"]
            if notice is not None and date.fromisoformat(notice) > cutoff:
                late += g["n"]
                continue
            if (
                type(g["n"]) is not int
                or g["n"] <= 0
                or type(g["positives"]) is not int
                or not 0 <= g["positives"] <= g["n"]
                or type(g["undated"]) is not bool
                or (notice is None and not g["undated"])
                or g["sse"].keys() != {*keys, "frequency"}
                or any(not isfinite(e) or not 0 <= e <= g["n"] for e in g["sse"].values())
            ):
                raise ValueError("Scores de validation invalides ou incomplets.")
            groups.append(dict(year=y, **g))
    years = sorted({g["year"] for g in groups})
    check_year = years[-1] if years else None
    rank_years = years[:-1]
    rank, ranking = _rank([g for g in groups if g["year"] != check_year], rank_years, keys)
    winner = ranking[0] if ranking else None
    candidate = winner["candidate"] if winner else None
    # Inspect only the winner on the control campaign. Never try the next candidate.
    check = _aggregate(
        [g for g in groups if g["year"] == check_year],
        ["frequency", candidate] if candidate else ["frequency"],
    )
    status, reason = _verdict(rank, len(rank_years), winner, check)
    return dict(
        region=region,
        status=status,
        reason=reason,
        candidate=candidate,
        rank_years=rank_years,
        rank_n=rank["n"],
        rank_positives=rank["positives"],
        rank_frequency=rank["brier"].get("frequency"),
        ranking=ranking,
        check_year=check_year,
        check_n=check["n"],
        check_positives=check["positives"],
        check_brier=check["brier"].get(candidate),
        check_frequency=check["brier"].get("frequency"),
        undated=rank["undated"] + check["undated"],
        late=late,
    )
