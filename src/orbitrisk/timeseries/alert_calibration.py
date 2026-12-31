"""Chronological calibration of out-of-sample yield-loss scores.

The threshold is tuned on the retained calibration sample. Its historical
statistics describe that selection, not an independent performance estimate.
"""

import math
from datetime import date
from numbers import Real
from typing import Any

from orbitrisk.catalog.harvest import DEPARTMENTS

Data = dict[str, Any]
EPSILON = 1e-6


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError("Nombre fini attendu.")
    return float(value)


def _probability(value: object) -> float:
    p = _number(value)
    if not 0 <= p <= 1:
        raise ValueError("Une probabilité ou un seuil doit être compris entre 0 et 1.")
    return p


def _actual(row: Data) -> int:
    if not isinstance(row, dict) or _number(row.get("actual")) not in (0, 1):
        raise ValueError("Chaque observation doit comporter une classe 0 ou 1.")
    return int(row["actual"])


def _f2(tp: int, fp: int, positives: int) -> float | None:
    denominator = 4 * positives + tp + fp
    return 5 * tp / denominator if denominator else None


def stats(rows: list[Data], probability: str, threshold: float | str) -> Data:
    """Score paired cases at a fixed threshold or at each row's own threshold."""
    if not isinstance(probability, str) or not probability or threshold == "":
        raise ValueError("Nom de colonne vide ou invalide.")
    if not isinstance(threshold, str):
        threshold = _probability(threshold)
    tp = fp = positives = 0
    errors = []
    for row in rows:
        y = _actual(row)
        p = _probability(row.get(probability))
        limit = _probability(row.get(threshold)) if isinstance(threshold, str) else threshold
        errors.append((p - y) ** 2)
        positives += y
        if p >= limit:
            tp += y
            fp += 1 - y
    n = len(rows)
    negatives = n - positives
    return dict(
        n=n,
        positives=positives,
        tp=tp,
        fp=fp,
        fn=positives - tp,
        tn=negatives - fp,
        recall=tp / positives if positives else None,
        precision=tp / (tp + fp) if tp + fp else None,
        fpr=fp / negatives if negatives else None,
        f2=_f2(tp, fp, positives),
        brier=math.fsum(errors) / n if n else None,
    )


def _logit(p: float, epsilon: float) -> float:
    p = min(1 - epsilon, max(epsilon, p))
    return math.log(p / (1 - p))


def apply(calibration: Data, probability: float) -> float:
    """Reuse fitted coefficients without importing scikit-learn, even after abstention."""
    if calibration.get("status") == "insufficient":
        raise ValueError("Historique insuffisant pour calibrer cette probabilité.")
    epsilon = _number(calibration.get("epsilon"))
    if not 0 < epsilon < 0.5 or 1 - epsilon == 1:
        raise ValueError("Bornes de calibration invalides.")
    logit = _logit(_probability(probability), epsilon)
    z = _number(calibration.get("coefficient")) * logit + _number(calibration.get("intercept"))
    exp = math.exp(-abs(z))
    return (1.0 if z >= 0 else exp) / (1.0 + exp)


def _threshold(points: list[Data], max_fpr_pct: int = 20) -> float | None:
    """Scan all 99 thresholds in descending order, adding ties as one group."""
    ordered = sorted(points, key=lambda r: r["calibrated"], reverse=True)
    positives = sum(r["actual"] for r in ordered)
    negatives = len(ordered) - positives
    best: tuple[float, int, float] | None = None
    tp = fp = 0
    for k in range(99, 0, -1):
        threshold = k / 100
        while tp + fp < len(ordered) and ordered[tp + fp]["calibrated"] >= threshold:
            y = ordered[tp + fp]["actual"]
            tp += y
            fp += 1 - y
        if tp == 0 or 100 * fp > max_fpr_pct * negatives:
            continue
        rank = (_f2(tp, fp, positives) or 0.0, -fp, threshold)
        if best is None or rank > best:
            best = rank
    return best[2] if best else None


def _date(year: object, month: object) -> str:
    if type(year) is not int or type(month) is not int:
        raise ValueError("Année et mois entiers attendus.")
    return date(year, month, 1).isoformat()


def calibrate(rows: list[Data], year: int, month: int, *, max_fpr_pct: int = 20) -> Data:
    """Fit an unweighted sigmoid on same-horizon scores through the N−2 campaign."""
    if type(max_fpr_pct) is not int or not 0 <= max_fpr_pct <= 100:
        raise ValueError("Le plafond doit être un pourcentage entier entre 0 et 100.")
    cutoff = _date(year, month)
    seen = set()
    eligible = []
    excluded = dict(horizon=0, lag=0, late=0)
    undated = 0
    for row in rows:
        actual = _actual(row)
        p = _probability(row.get("balanced"))
        _date(row.get("year"), row.get("month"))
        code = row.get("department")
        if not isinstance(code, str) or code not in DEPARTMENTS:
            raise ValueError("Département invalide.")
        key = (row["year"], code, row["month"])
        if key in seen:
            raise ValueError("Doublon de département, campagne et horizon.")
        seen.add(key)
        if "available_on" not in row or not isinstance(row.get("undated"), bool):
            raise ValueError("Disponibilité de la récolte non renseignée.")
        available = row["available_on"]
        if available is not None and (
            not isinstance(available, str) or date.fromisoformat(available).isoformat() != available
        ):
            raise ValueError("Date de disponibilité invalide.")
        if row["month"] != month:
            excluded["horizon"] += 1
        elif row["year"] > year - 2:
            excluded["lag"] += 1
        elif available is not None and available > cutoff:
            excluded["late"] += 1
        else:
            undated += int(available is None or row["undated"])
            eligible.append(dict(year=row["year"], department=code, balanced=p, actual=actual))

    eligible.sort(key=lambda r: (r["year"], r["department"]))
    years = sorted({r["year"] for r in eligible})
    positives = sum(r["actual"] for r in eligible)
    negatives = len(eligible) - positives
    result: Data = dict(
        status="insufficient",
        reason="Il faut au moins trois campagnes, dix baisses et dix non-baisses.",
        year=year,
        month=month,
        cutoff=cutoff,
        years=years,
        n=len(eligible),
        positives=positives,
        negatives=negatives,
        undated=undated,
        excluded=excluded,
        coefficient=None,
        intercept=None,
        epsilon=EPSILON,
        threshold=None,
        historical=None,
    )
    if len(years) < 3 or min(positives, negatives) < 10:
        return result

    from sklearn.linear_model import LogisticRegression

    x = [[_logit(r["balanced"], EPSILON)] for r in eligible]
    model = LogisticRegression(C=1.0, class_weight=None, max_iter=1000).fit(
        x, [r["actual"] for r in eligible]
    )
    result.update(
        status="abstain",
        reason=f"Aucun seuil ne détecte une baisse avec au plus {max_fpr_pct} % de fausses alertes "
        "parmi les non-baisses.",
        coefficient=float(model.coef_[0, 0]),
        intercept=float(model.intercept_[0]),
    )
    if result["coefficient"] <= 0 or len({feature[0] for feature in x}) == 1:
        # A non-increasing fit must not turn a low score into a priority alert.
        result.update(
            coefficient=0.0,
            intercept=math.log(positives / negatives),
            reason="Pente non positive ou score constant. Seule la fréquence historique "
            "est conservée, sans alerte.",
        )
        return result
    for row in eligible:
        row["calibrated"] = apply(result, row["balanced"])
    threshold = _threshold(eligible, max_fpr_pct)
    if threshold is not None:
        result.update(
            status="ok",
            reason=None,
            threshold=threshold,
            historical=stats(eligible, "calibrated", threshold),
        )
    return result
