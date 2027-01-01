"""Vineyard indices for the month shared with the last weather observations."""

import json
from collections import defaultdict
from datetime import date
from statistics import mean
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import (
    fields,
    frost_extra,
    frost_imagery,
    season,
    season_metrics,
    vineyards,
    wine_calendar,
)
from orbitrisk.timeseries import frost_pairs
from orbitrisk.timeseries.wine_calendar import HORIZONS

Data = dict[str, Any]
Table = dict[tuple[str, int, int], list[Data]]
INDICES = ("ndvi", "ndmi")


def _usable(shot: Data, pixels: int, grid: frost_pairs.Grid) -> bool:
    """Keep the original unquantized means. Cross-check them against the 20 m maps."""
    valid = int(shot["valid_pixels"])
    ok = valid >= season_metrics.MIN_VALID and valid >= season_metrics.MIN_COVERAGE * pixels
    if (
        pixels <= 0
        or pixels != shot["pixels"]
        or ok != (shot["status"] == "ok")
        or shot["coverage_pct"] != round(100 * valid / pixels, 2)
    ):
        raise ValueError("Couverture de la prise de vue incompatible avec le masque de vigne.")
    if ok:
        # Quantization to 0.01 and rounding the original means to six decimal places.
        mapped = (grid[:, grid[0] <= 200].mean(axis=1) - 100) / 100
        for i, index in enumerate(INDICES):
            value = shot[index]
            if not -1 <= value <= 1 or abs(mapped[i] - value) > 0.005001:
                raise ValueError("Indice Sentinel-2 incompatible avec les cellules claires.")
    return ok


def load() -> Table:
    """Index individually verified shots by department, vintage and acquisition month."""
    files = wine_calendar.report()["files"]
    table: Table = {}
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        records, sources = [
            json.loads(fields._verified(z, name, files[name]))
            for name in ("observations.json", "sources.json")
        ]
        for key, source in sources["images"].items():
            frost_extra._validate(key, source)
        for label, record in records.items():
            code, year = record["department"], record["year"]
            windows = record["windows"]
            if (
                label != f"{code}-{year}"
                or record["mask_year"] != year - 2
                or [w["position"] for w in windows] != [0, 1, 2]
            ):
                raise ValueError("Campagne ou fenêtres RPG incompatibles.")
            for w in windows:
                if not w["shots"]:
                    continue
                mask = frost_imagery._mask(z, w)
                grids = frost_imagery._grids(z, w, mask, year)
                for shot in w["shots"]:
                    proof = sources["images"][shot["scene_id"]]
                    expected = f"pixels/{label}-{w['position']}-{shot['month']}-{shot['half']}"
                    if shot["key"] != expected or any(
                        shot[k] != proof[k] for k in ("date", "available")
                    ):
                        raise ValueError("Édition de la scène Sentinel-2 incompatible.")
                extra, extra_grids = frost_extra.read(code, year, w)
                grids.update(extra_grids)
                seen: set[str] = set()
                for shot in [*w["shots"], *extra]:
                    key = shot["key"]
                    if shot["date"] in seen:
                        raise ValueError("Même prise de vue comptée deux fois dans une fenêtre.")
                    seen.add(shot["date"])
                    if not _usable(shot, w["pixels"], grids[key]):
                        continue
                    # Keep no measurements from the separate fixed-2018 control masks.
                    row = {k: v for k, v in shot.items() if k not in ("fixed", "bands_sha256")}
                    row.update({k: w[k] for k in ("crs", "lon", "lat", "mask_key", "mask_sha256")})
                    table.setdefault((code, year, shot["month"]), []).append(row)
    return table


def project(
    table: Table, code: str, year: int, horizon: int, cutoff: date, dated: bool
) -> Data | None:
    """Filter before averaging, including for historical observations in each training set."""
    if horizon not in HORIZONS or cutoff != date(cutoff.year, horizon, 1) or year > cutoff.year:
        raise ValueError("Échéance ou campagne Sentinel-2 incompatible.")
    month = horizon - 2
    deadline = cutoff.isoformat()
    by_day: dict[str, list[Data]] = defaultdict(list)
    for shot in table.get((code, year, month), []):
        if shot["date"] >= deadline:
            continue
        # The extra schedule used retrospective gaps in frost pairs, even for early editions.
        if dated and (shot["key"].startswith("extra/") or shot["available"] >= deadline):
            continue
        by_day[shot["date"]].append(shot)
    if not by_day:
        return None
    dates = sorted(by_day)
    shots = [s for day in dates for s in by_day[day]]
    # Equal weight per clear window on a date, then equal weight per acquisition date.
    x = {"s2_" + k: mean(mean(s[k] for s in by_day[d]) for d in dates) for k in INDICES}
    return dict(
        x=x,
        month=month,
        mask_year=year - 2,
        dates=dates,
        available=max(s["available"] for s in shots),
        windows=len({s["position"] for s in shots}),
        shots=shots,
        preview=max(by_day[dates[-1]], key=lambda s: s["valid_pixels"]),
    )


def image(preview: Data, index: season.Index) -> bytes:
    """Render one retained window. The preview has no extra weight in the model."""
    source = frost_extra if preview["key"].startswith("extra/") else wine_calendar
    with ZipFile(source.SNAPSHOT) as z:
        pixels = wine_calendar._pixels(z, preview)[int(index == "ndmi")]
    return vineyards._png(preview, fields._palette(index)[pixels])
