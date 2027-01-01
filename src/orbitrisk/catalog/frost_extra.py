"""Read the pinned, additional Sentinel-2 dates on phase 38 vineyard grids."""

import hashlib
import json
from datetime import date
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import dated_assets, fields, frost_imagery, wine_calendar, wine_frost
from orbitrisk.timeseries import frost_pairs

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_suffix(".zip")


def _validate(key: str, source: Data) -> None:
    assets = source["assets"]
    if source["scene_id"] != key or set(assets) != set(dated_assets.BANDS):
        raise ValueError("Identifiant ou bandes Sentinel-2 incompatibles.")
    stamps = [dated_assets._instant(source[k]) for k in ("created", "updated")]
    stamps.extend(parsedate_to_datetime(asset["last_modified"]) for asset in assets.values())
    if (
        min(stamps).date().isoformat() < source["date"]
        or max(stamps).date().isoformat() != source["available"]
    ):
        raise ValueError("Date d’édition incohérente avec les métadonnées et les bandes.")


@lru_cache(maxsize=1)
def report() -> Data:
    with ZipFile(SNAPSHOT) as z:
        raw = z.read("report.json")
    data: Data = json.loads(raw)
    if (
        data["schema"] != 1
        or data["calendar_sha256"] != wine_calendar.report()["version"]
        or data["frost_sha256"] != wine_frost.report()["version"]
    ):
        raise ValueError("Édition de référence incompatible avec les scènes supplémentaires.")
    for key, source in data["items"].items():
        _validate(key, source)
    return data | dict(version=hashlib.sha256(raw).hexdigest())


def read(code: str, year: int, window: Data) -> tuple[list[Data], dict[str, frost_pairs.Grid]]:
    """Return additional dates only. Check both the original mask and each new grid."""
    data = report()
    label = f"{code}-{year}-{window['position']}"
    if not window["shots"]:
        return [], {}
    row = data["windows"].get(label)
    if row is None:
        return [], {}
    if any(row[k] != window[k] for k in ("mask_key", "mask_sha256", "crs", "transform")):
        raise ValueError("Masque ou grille RPG différent de la fenêtre supplémentaire.")
    shots = row["shots"]
    dates = {s["date"] for s in window["shots"]}
    for shot in shots:
        day = date.fromisoformat(shot["date"])
        source = data["items"][shot["scene_id"]]
        if (
            day.year != year
            or shot["date"] in dates
            or shot["date"] != source["date"]
            or shot["available"] != source["available"]
            or shot["key"] != f"extra/{label}-{day}"
        ):
            raise ValueError("Date supplémentaire dupliquée ou incohérente.")
        dates.add(shot["date"])
    with ZipFile(wine_calendar.SNAPSHOT) as baseline, ZipFile(SNAPSHOT) as z:
        mask = frost_imagery._mask(baseline, window)
        grids = frost_imagery._grids(z, window | dict(shots=shots), mask, year)
    return shots, grids


def verify() -> None:
    """Offline cross-check across the pinned calendar and all published additions."""
    data = report()
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        key = "observations.json"
        records = json.loads(fields._verified(z, key, wine_calendar.report()["files"][key]))
    expected = {(row["site"], row["scene_id"]) for row in data["schedule"]}
    if len(expected) != len(data["schedule"]):
        raise ValueError("Acquisition planifiée deux fois.")
    obtained: set[tuple[str, str]] = set()
    count = 0
    for name in data["windows"]:
        code, year, pos = name.split("-")
        key = f"{code}-{year}"
        shots, grids = read(code, int(year), records[key]["windows"][int(pos)])
        obtained.update((key, s["scene_id"]) for s in shots)
        count += len(grids)
    if not count or count != data["summary"]["shots"] or obtained != expected:
        raise ValueError("Nombre de scènes supplémentaires incorrect.")
