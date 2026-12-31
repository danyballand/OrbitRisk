"""Unweighted scores for one aligned, non-empty set of harvest predictions."""

import math
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from statistics import median

import numpy as np

Scores = dict[str, int | float | None]


def _values(values: Sequence[float]) -> list[float]:
    data = np.asarray(values)
    if data.ndim != 1 or data.dtype.kind not in "biuf" or not np.isfinite(data).all():
        raise ValueError("Une série de valeurs numériques finies est attendue.")
    return [float(v) for v in data]


def _classification(actual: list[float], predicted: list[float]) -> Scores:
    if any(y not in (0, 1) for y in actual) or any(p < 0 or p > 1 for p in predicted):
        raise ValueError(
            "Les classes doivent valoir 0 ou 1 et les probabilités rester entre 0 et 1."
        )
    positives: list[float] = []
    negatives: list[float] = []
    for y, p in zip(actual, predicted, strict=True):
        (positives if y else negatives).append(p)

    n = len(actual)
    tp = sum(p >= 0.5 for p in positives)
    fp = sum(p >= 0.5 for p in negatives)
    tn = len(negatives) - fp
    auc = None
    if positives and negatives:
        # Count each correctly ranked pair twice and each tie once.
        negatives.sort()
        wins = sum(bisect_left(negatives, p) + bisect_right(negatives, p) for p in positives)
        auc = wins / (2 * len(positives) * len(negatives))
    return dict(
        n=n,
        positives=len(positives),
        brier=math.fsum((p - y) ** 2 for y, p in zip(actual, predicted, strict=True)) / n,
        auc=auc,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / len(positives) if positives else None,
        accuracy=(tp + tn) / n,
        tp=tp,
        tn=tn,
        fp=fp,
        fn=len(positives) - tp,
    )


def score(target: str, actual: Sequence[float], predicted: Sequence[float]) -> Scores:
    """Score raw predictions. Undefined metrics are null, including R² for constant yields."""
    observed, estimates = _values(actual), _values(predicted)
    n = len(observed)
    if not n or len(estimates) != n:
        raise ValueError("Les observations et prévisions doivent être non vides et alignées.")
    if target == "drop_10":
        return _classification(observed, estimates)
    if target not in ("yield_ha", "change_pct"):
        raise ValueError("Cible de prévision inconnue.")

    errors = [p - y for y, p in zip(observed, estimates, strict=True)]
    absolute = [abs(e) for e in errors]
    squared = math.fsum(e * e for e in errors)
    if not math.isfinite(squared):
        raise ValueError("Écarts de prévision hors limites numériques.")
    r2 = None
    if min(observed) != max(observed):
        mean = math.fsum(observed) / n
        total = math.fsum((y - mean) ** 2 for y in observed)
        if total:
            r2 = 1 - squared / total
    return dict(
        n=n,
        mae=math.fsum(absolute) / n,
        rmse=math.sqrt(squared / n),
        bias=math.fsum(errors) / n,
        r2=r2,
        median_ae=median(absolute),
    )
