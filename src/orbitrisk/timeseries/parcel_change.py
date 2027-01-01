"""May-to-May changes on fixed field footprints, independent of yearly RPG identifiers."""

from datetime import date
from typing import Any

import numpy as np
from numpy.typing import NDArray

from orbitrisk.catalog import harvest

Data = dict[str, Any]
Grid = NDArray[np.uint8]
# Values are stable codes in the exported raster, not lexicographic ranks.
CROPS = ("wine", "wheat", "maize", "potato", "carrot")
MIN_PIXELS = 25
MIN_PCT = 70
MAX_DAYS = 10
MIN_DELTA = 15  # hundredths of NDVI
STATUSES = ("initial", "unknown", "unavailable", "rotation", "drop", "rise", "stable")
POLICY = dict(
    min_pixels=MIN_PIXELS,
    min_pct=MIN_PCT,
    max_days=MAX_DAYS,
    min_delta=MIN_DELTA / 100,
    crop_ids={c: i + 1 for i, c in enumerate(CROPS)},
    reference=2025,
    cell_m=10,
    border_m=10,
    month=5,
)


def enough(count: int, total: int) -> bool:
    return count >= MIN_PIXELS and count * 100 >= MIN_PCT * total


def _mean(values: Grid) -> float:
    return round(int(values.sum()) / (values.size * 100) - 1, 6)


def series(
    crop: harvest.Crop,
    dates: list[str],
    ndvi: Grid,
    masks: Grid,
) -> list[Data]:
    """Arrays are [year, cell]. Columns always refer to the same 10 m centres."""
    stamps = [date.fromisoformat(d) for d in dates]
    if (
        ndvi.ndim != 2
        or masks.shape != ndvi.shape
        or ndvi.shape[0] != len(dates)
        or not ndvi.size
        or ndvi.dtype != np.uint8
        or masks.dtype != np.uint8
        or np.any((ndvi > 200) & (ndvi != 255))
        or masks.max() > len(CROPS)
        or any(d.month != 5 or d.year != stamps[0].year + i for i, d in enumerate(stamps))
    ):
        raise ValueError("Grilles de pixels, classes ou dates de mai incompatibles.")
    ref = CROPS.index(crop) + 1
    total = ndvi.shape[1]
    result: list[Data] = []
    clear = ndvi != 255
    for i, current in enumerate(stamps):
        counts = np.bincount(masks[i], minlength=len(CROPS) + 1)
        high = int(counts[1:].argmax()) + 1
        dominant = CROPS[high - 1] if counts[high] * 100 >= MIN_PCT * total else None
        pixels = int(clear[i].sum())
        row: Data = dict(
            year=current.year,
            date=dates[i],
            pixels=pixels,
            ndvi=_mean(ndvi[i, clear[i]]) if enough(pixels, total) else None,
            dominant=dominant,
            dominant_pct=round(100 * int(counts[high]) / total, 2) if dominant else None,
            share_pct=round(100 * int(counts[ref]) / total, 2),
            day_gap=None,
            previous=None,
            common=0,
            before=None,
            after=None,
            delta=None,
            status="initial",
            reason="Première année de la série.",
        )
        result.append(row)
        if i == 0:
            continue
        gap = abs(current.day - stamps[i - 1].day)
        old = result[i - 1]["dominant"]
        row.update(previous=dates[i - 1], day_gap=gap)
        if total < MIN_PIXELS:
            row.update(status="unavailable", reason="Emprise de moins de 25 pixels.")
        elif not old or not dominant:
            row.update(
                status="unknown",
                reason="Culture dominante indéterminée pour au moins une des deux années.",
            )
        elif old != dominant:
            # RPG declarations are independent of cloud and of the date of the optical pass.
            row.update(
                status="rotation",
                reason="Deux cultures dominantes différentes. La durée du changement est inconnue.",
            )
        else:
            common = clear[i - 1] & clear[i] & (masks[i - 1] == high) & (masks[i] == high)
            n = int(common.sum())
            row.update(common=n)
            if gap > MAX_DAYS:
                row.update(
                    status="unavailable", reason="Prises espacées de plus de 10 jours en mai."
                )
            elif not enough(n, total):
                row.update(
                    status="unavailable",
                    reason="Moins de 25 pixels ou de 70 % de l’emprise en commun.",
                )
            else:
                earlier = ndvi[i - 1, common]
                later = ndvi[i, common]
                delta = int(later.sum()) - int(earlier.sum())
                limit = MIN_DELTA * n
                status = "drop" if delta <= -limit else "rise" if delta >= limit else "stable"
                row.update(
                    status=status,
                    reason=None,
                    before=_mean(earlier),
                    after=_mean(later),
                    delta=round(delta / (100 * n), 6),
                )
    return result


def stats(rows: list[Data]) -> dict[str, int]:
    counts = dict.fromkeys(STATUSES, 0)
    for row in rows:
        counts[row["status"]] += 1
    return dict(total=len(rows), **counts)
