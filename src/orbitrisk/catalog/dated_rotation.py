"""Retrospective rotation audit of two-year-old RPG masks at the 30 central sites.

The precise WFS editions have no confirmed publication timestamps. Nothing
from this diagnostic is supplied to a prediction model. The current mask is
used only for overlap metrics, never to select a site or an observation.
"""

from collections.abc import Mapping
from datetime import date
from typing import Any
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import dated_assets, fields, harvest, parcel_scenes, season_metrics
from orbitrisk.catalog.parcel_sites import SITES

Data = dict[str, Any]
YEARS = (2022, 2023, 2024, 2025)


def _overlap(proxy: season_metrics.Mask, current: season_metrics.Mask) -> Data:
    if proxy.shape != current.shape:
        raise ValueError("Grilles de masques différentes.")
    n, m = int(proxy.sum()), int(current.sum())
    matched = int((proxy & current).sum())
    union = n + m - matched
    return dict(
        proxy_pixels=n,
        current_pixels=m,
        intersection_pixels=matched,
        union_pixels=union,
        precision=matched / n if n else None,
        recall=matched / m if m else None,
        iou=matched / union if union else None,
    )


def _quality(proxy: season_metrics.Mask, clear: season_metrics.Mask) -> tuple[int, str]:
    if proxy.shape != clear.shape:
        raise ValueError("Grilles de l’image et du masque différentes.")
    n, count = int(proxy.sum()), int((proxy & clear).sum())
    if not n:
        return 0, "no_crop"
    if count < season_metrics.MIN_VALID:
        return count, "sparse"
    if count < season_metrics.MIN_COVERAGE * n:
        return count, "cloudy"
    return count, "ok"


def _observations(
    archive: ZipFile,
    campaign: Data,
    proxy: season_metrics.Mask,
    editions: Mapping[str, Data],
    cutoff: date,
) -> Data:
    """Count the common NDVI/NDMI support, even when whole-site quality failed."""
    (may,) = [m for m in campaign["months"] if m["month"] == 5]
    if [shot["half"] for shot in may["shots"]] != [1, 2]:
        raise ValueError("Quinzaines de mai incomplètes.")
    result: Data = dict(available_windows=0, usable_windows=0)
    for shot in may["shots"]:
        half, key = shot["half"], shot["scene_id"]
        stamp = editions.get(key, {})
        version = stamp.get("available")
        pixels = None
        status = "undated" if key else "missing"
        if key:
            day = date.fromisoformat(shot["date"])
            if (day.year, day.month, 1 if day.day <= 15 else 2) != (cutoff.year, 5, half):
                raise ValueError("Acquisition hors de la quinzaine prévue.")
            if stamp and (stamp["scene_id"] != key or stamp["date"] != shot["date"]):
                raise ValueError("Version Sentinel-2 différente de celle des cartes.")
            if version is not None:
                available = date.fromisoformat(version)
                if available < day:
                    raise ValueError("Édition antérieure à la prise de vue.")
                if available >= cutoff:
                    status = "late"
                else:
                    # _grid confirms that both bands share the same invalid pixels.
                    clear = fields._grid(archive, shot)[0] != 254
                    pixels, status = _quality(proxy, clear)
                    result["available_windows"] += 1
                    result["usable_windows"] += int(status == "ok")
        result.update(
            {
                f"scene_id_{half}": key,
                f"date_{half}": shot["date"],
                f"available_{half}": version,
                f"clear_pixels_{half}": pixels,
                f"status_{half}": status,
            }
        )
    return result


def _mask(
    archive: ZipFile, origin: ZipFile, campaign: Data, crop: harvest.Crop, code: str
) -> season_metrics.Mask:
    key = f"{crop}/{code}-{campaign['year']}"
    if campaign["mask_key"] == "masks/" + key:
        return fields._mask(archive, campaign).astype(bool)
    # Fields omits a culture only if no 10 m centre was recorded in any year.
    # Check its original packed mask before treating an omitted site as empty.
    if origin.read(key) != bytes((2 * season_metrics.SIDE) ** 2 // 8):
        raise ValueError("Masque de culture absent du pilote Sentinel-2.")
    return np.zeros((season_metrics.SIDE, season_metrics.SIDE), dtype=bool)


def audit(crop: harvest.Crop, *, editions: Mapping[str, Data] | None = None) -> list[Data]:
    """One row per central site and year. Ratios with zero denominators are undefined."""
    if editions is None:
        editions = {
            key: dated_assets.evidence(item) for key, item in dated_assets._scenes().items()
        }
    # A complete time series for each centre, including crops absent throughout.
    sites = {
        site["code"]: site for other in harvest.LABELS for site in fields.report(other)["sites"]
    }
    sites.update({s["code"]: s for s in fields.report(crop)["sites"]})
    rows = []
    with ZipFile(fields.SNAPSHOT) as archive, ZipFile(parcel_scenes.SNAPSHOT) as origin:
        for code, (name, _, _) in SITES.items():
            campaigns = {s["year"]: s for s in sites[code]["seasons"]}
            for year in YEARS:
                previous, campaign = campaigns[year - 2], campaigns[year]
                if any(previous[k] != campaign[k] for k in ("crs", "transform")):
                    raise ValueError("Décalage des grilles RPG entre les deux années.")
                proxy = _mask(archive, origin, previous, crop, code)
                current = _mask(archive, origin, campaign, crop, code)
                cutoff = date(year, 7, 1)
                rows.append(
                    dict(
                        crop=crop,
                        department=code,
                        name=name,
                        year=year,
                        as_of=cutoff.isoformat(),
                        mask_year=year - 2,
                        verified_rpg_version=False,
                        **_overlap(proxy, current),
                        **_observations(archive, campaign, proxy, editions, cutoff),
                    )
                )
    return rows
