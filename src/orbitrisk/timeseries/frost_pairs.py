"""Pair Sentinel-2 scenes across observed frost episodes on identical vineyard cells."""

from base64 import b64encode
from datetime import date, timedelta
from typing import Any

import numpy as np
from numpy.typing import NDArray

from orbitrisk.catalog import season_metrics

Data = dict[str, Any]
Grid = NDArray[np.uint8]
Labels = NDArray[np.uint16]
LIMIT = 21
MIN_PARCEL = 5
NAMES = ("ndvi", "ndmi")


def episodes(dates: list[str], year: int) -> list[Data]:
    """Group consecutive UTC days, including spells crossing calendar months."""
    if sorted(set(dates)) != dates:
        raise ValueError("Jours de gel en double ou désordonnés.")
    result: list[Data] = []
    previous = None
    for iso in dates:
        day = date.fromisoformat(iso)
        if not date(year, 3, 1) <= day < date(year, 7, 1):
            raise ValueError("Gel hors du printemps de la campagne.")
        if previous is None or day - previous != timedelta(days=1):
            result.append(dict(start=iso, end=iso, days=1))
        else:
            result[-1]["end"] = iso
            result[-1]["days"] += 1
        previous = day
    return result


def candidates(event: Data, shots: list[Data], maps: dict[str, Grid], total: int) -> list[Data]:
    """Rank candidates by elapsed time then clear area, independent of the index change."""
    start, end = map(date.fromisoformat, (event["start"], event["end"]))
    result = []
    for a in shots:
        left = (start - date.fromisoformat(a["date"])).days
        if not 1 <= left <= LIMIT:
            continue
        for b in shots:
            right = (date.fromisoformat(b["date"]) - end).days
            if not 1 <= right <= LIMIT:
                continue
            common = (maps[a["key"]][0] <= 200) & (maps[b["key"]][0] <= 200)
            matched = int(common.sum())
            if matched < season_metrics.MIN_VALID or matched < season_metrics.MIN_COVERAGE * total:
                continue
            result.append(
                dict(
                    before=a,
                    after=b,
                    matched=matched,
                    available=max(a["available"], b["available"]),
                    rank=(left + right, max(left, right), -matched, a["key"], b["key"]),
                )
            )
    return sorted(result, key=lambda r: r["rank"])


def select(groups: list[list[Data]], cutoff: str | None = None) -> list[Data]:
    """Filter editions before choosing, then deduplicate episodes sharing a scene pair."""
    chosen = {}
    for group in groups:
        for pair in group:
            if cutoff is None or pair["available"] < cutoff:
                chosen[pair["before"]["key"], pair["after"]["key"]] = pair
                break
    return list(chosen.values())


def _metrics(values: NDArray[np.int16]) -> Data:
    before, after = values
    diff = after - before
    return dict(
        before=round(float(before.mean()) / 100, 6),
        after=round(float(after.mean()) / 100, 6),
        delta=round(float(diff.mean()) / 100, 6),
        declining_pct=round(float(np.mean(diff <= -5)) * 100, 2),
    )


def _encode(pixels: NDArray[Any]) -> str:
    return b64encode(pixels.tobytes()).decode("ascii")


def measure(first: Grid, last: Grid, labels: Labels, ids: list[str], *, render: bool) -> Data:
    """Compare only co-visible 20 m samples. Never subtract unsigned bytes."""
    shape = (2, season_metrics.SIDE, season_metrics.SIDE)
    if first.shape != shape or last.shape != shape or labels.shape != shape[1:]:
        raise ValueError("Grilles de comparaison incompatibles.")
    for pixels in (first, last):
        if (
            pixels.dtype != np.uint8
            or np.any((pixels > 200) & (pixels < 254))
            or not np.array_equal(pixels[0] >= 254, pixels[1] >= 254)
            or not np.array_equal(pixels[0] == 255, pixels[1] == 255)
        ):
            raise ValueError("Valeurs ou masques des indices incompatibles.")
    mask = first[0] != 255
    if (
        not np.array_equal(mask, last[0] != 255)
        or labels.max() >= len(ids)
        or np.any(labels[~mask])
        or not ids
        or ids[0]
        or len(ids) != len(set(ids))
    ):
        raise ValueError("Masque ou identifiants de parcelles incompatibles.")
    both = (first[0] <= 200) & (last[0] <= 200)
    total, n = int(mask.sum()), int(both.sum())
    if n < season_metrics.MIN_VALID or n < season_metrics.MIN_COVERAGE * total:
        raise ValueError("Couverture commune insuffisante.")
    result: Data = dict(pixels=total, matched=n, coverage_pct=round(100 * n / total, 2))
    values = np.stack([first[:, both], last[:, both]]).astype(np.int16) - 100
    result.update({name: _metrics(values[:, b]) for b, name in enumerate(NAMES)})
    if not render:
        return result
    common_labels = labels[both]
    sizes = np.bincount(labels.ravel(), minlength=len(ids))
    counts = np.bincount(common_labels, minlength=len(ids))
    retained = np.zeros(len(ids), dtype="<u2")
    parcels: list[Data] = []
    for label in range(1, len(ids)):
        count, size = int(counts[label]), int(sizes[label])
        if count < MIN_PARCEL or count < season_metrics.MIN_COVERAGE * size:
            continue
        retained[label] = label
        part = values[:, :, common_labels == label]
        parcels.append(
            dict(
                id=ids[label],
                label=label,
                pixels=size,
                matched=count,
                coverage_pct=round(100 * count / size, 2),
                **{name: _metrics(part[:, b]) for b, name in enumerate(NAMES)},
            )
        )
    grid = dict(labels=_encode(retained[labels]))
    for side, source in (("before", first), ("after", last)):
        for b, name in enumerate(NAMES):
            layer = source[b].copy()
            layer[mask & ~both] = 254
            grid[name + "_" + side] = _encode(layer)
    return result | dict(parcels=sorted(parcels, key=lambda p: (-p["matched"], p["id"])), grid=grid)


def reference(
    pair: Data,
    year: int,
    months: list[Data],
    shots: list[Data],
    maps: dict[str, Grid],
    event_before: Grid,
    event_after: Grid,
) -> Data | None:
    """Match one clear, frost-free interval per control year, never by the observed change."""
    target = [date.fromisoformat(pair[k]["date"]) for k in ("before", "after")]
    if year == target[0].year:
        return None
    start, end = (d.replace(year=year) for d in target)
    candidates = []
    for a in shots:
        left = date.fromisoformat(a["date"])
        if abs((left - start).days) > 7:
            continue
        for b in shots:
            right = date.fromisoformat(b["date"])
            if right <= left or abs((right - end).days) > 7:
                continue
            # Also cover the exact calendar interval, even if the two shots lie inside it.
            low, high = min(start, left), max(end, right)
            relevant = [m for m in months if low.month <= m["month"] <= high.month]
            if [m["month"] for m in relevant] != list(range(low.month, high.month + 1)) or any(
                m["year"] != year
                or m["frost_days"] is None
                or any(low.isoformat() <= iso <= high.isoformat() for iso in m["frost_dates"])
                for m in relevant
            ):
                continue
            first, last = maps[a["key"]], maps[b["key"]]
            common = (
                (event_before[0] <= 200)
                & (event_after[0] <= 200)
                & (first[0] <= 200)
                & (last[0] <= 200)
            )
            n = int(common.sum())
            if n < season_metrics.MIN_VALID or n < season_metrics.MIN_COVERAGE * pair["pixels"]:
                continue
            rank = (abs((left - start).days) + abs((right - end).days), -n, a["key"], b["key"])
            candidates.append((rank, a, b, common))
    if not candidates:
        return None
    _, a, b, common = min(candidates, key=lambda x: x[0])
    result: Data = dict(
        year=year,
        before=a["date"],
        after=b["date"],
        matched=int(common.sum()),
        keys=[a["key"], b["key"]],
        scenes=[a["scene_id"], b["scene_id"]],
    )
    for i, name in enumerate(NAMES):
        event = (event_after[i, common].mean() - event_before[i, common].mean()) / 100
        other = (maps[b["key"]][i, common].mean() - maps[a["key"]][i, common].mean()) / 100
        result[name] = dict(
            event=round(float(event), 6),
            reference=round(float(other), 6),
            contrast=round(float(event - other), 6),
        )
    return result
