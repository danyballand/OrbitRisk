"""Reconstruct spring frost observations and candidate pairs from the dated pilot."""

import json
from datetime import date
from typing import Any
from zipfile import ZipFile

import numpy as np
from pyproj import Geod

from orbitrisk.catalog import fields, frost_parcels, season_metrics, wine_calendar
from orbitrisk.timeseries import dated
from orbitrisk.timeseries import frost_pairs as fp
from orbitrisk.timeseries import wine_calendar as calendar

Data = dict[str, Any]
YEARS = tuple(range(2018, 2026))
GEOD = Geod(ellps="WGS84")


def _mask(archive: ZipFile, window: Data) -> season_metrics.Mask:
    raw = fields._verified(archive, window["mask_key"], window["mask_sha256"])
    data = np.unpackbits(np.frombuffer(raw, dtype=np.uint8))
    mask = data.reshape(season_metrics.SIDE, season_metrics.SIDE).astype(np.bool_)
    if int(mask.sum()) != window["pixels"]:
        raise ValueError("Nombre de cellules du masque incompatible.")
    return mask


def _grids(
    archive: ZipFile, window: Data, mask: season_metrics.Mask, year: int
) -> dict[str, fp.Grid]:
    grids = {}
    for shot in window["shots"]:
        day = date.fromisoformat(shot["date"])
        key = shot["key"]
        if (
            key in grids
            or shot["transform"] != window["transform"]
            or shot["position"] != window["position"]
            or not date(year, 3, 1) <= day < date(year, 7, 1)
            or day.month != shot["month"]
            or not dated.known(shot["available"], day, date.max)
        ):
            raise ValueError("Prise de vue incompatible avec la campagne ou la fenêtre.")
        pixels = np.frombuffer(fields._verified(archive, key, shot["sha256"]), dtype=np.uint8)
        pair = pixels.reshape(2, season_metrics.SIDE, season_metrics.SIDE)
        if (
            not np.all((pair != 255) == mask)
            or int((pair[0] <= 200).sum()) != shot["valid_pixels"]
            or not np.array_equal(pair[0] == 254, pair[1] == 254)
            or np.any((pair > 200) & (pair < 254))
        ):
            raise ValueError("Masque ou couverture Sentinel-2 incompatible.")
        grids[key] = pair
    return grids


def _shot(shot: Data) -> Data:
    return {k: shot[k] for k in ("date", "available", "scene_id", "key", "sha256")}


def _season(
    src: ZipFile, labels_src: ZipFile, site: Data, record: Data, weather: Data
) -> tuple[Data, Data]:
    year = record["year"]
    code = site["code"]
    cutoff = date(year, 8, 1)
    if record["mask_year"] != year - 2 or record["department"] != code:
        raise ValueError("Millésime ou département RPG incorrect.")
    station = site["station"]
    climate = calendar.project(weather, station, year, cutoff)
    stamp = climate["available"]
    if not stamp:
        raise ValueError("Dates des observations météorologiques manquantes.")
    months = weather[f"{station}-{year}"]["months"]
    missing = [m["month"] for m in months if m["frost_days"] is None]
    dates = [d for m in months if m["frost_days"] is not None for d in m["frost_dates"]]
    events: list[Data] = [e | dict(pairs=[], reason=None) for e in fp.episodes(dates, year)]
    groups = []
    for window in record["windows"]:
        if not window["shots"] or not events:
            continue
        mask = _mask(src, window)
        maps = _grids(src, window, mask, year)
        labels, ids = frost_parcels.read(labels_src, code, year, window, mask)
        distance = (
            GEOD.inv(window["lon"], window["lat"], site["station_lon"], site["station_lat"])[2]
            / 1000
        )
        for event in events:
            candidates = fp.candidates(event, window["shots"], maps, window["pixels"])
            if not candidates:
                continue
            group = []
            for j, candidate in enumerate(candidates):
                a, b = candidate["before"], candidate["after"]
                values = fp.measure(maps[a["key"]], maps[b["key"]], labels, ids, render=j == 0)
                available = max(stamp, candidate["available"])
                pair = dict(
                    **{
                        k: window[k]
                        for k in (
                            "position",
                            "lon",
                            "lat",
                            "crs",
                            "transform",
                            "mask_key",
                            "mask_sha256",
                        )
                    },
                    before=_shot(a),
                    after=_shot(b),
                    available=available,
                    timely=available < cutoff.isoformat(),
                    distance_km=round(distance, 3),
                    frost_dates=[d for d in dates if a["date"] < d < b["date"]],
                    **values,
                )
                if j == 0:
                    event["pairs"].append(pair)
                group.append(
                    {
                        k: pair[k]
                        for k in ("before", "after", "available", "ndvi", "ndmi", "matched")
                    }
                )
            groups.append(group)
    for event in events:
        if not event["pairs"]:
            event["reason"] = (
                "Aucune paire à 21 jours ou moins de chaque côté avec assez de cellules communes."
            )
    reason = None
    if not events:
        reason = (
            "Aucun gel observé sur les mois suffisamment renseignés."
            if not missing
            else "Météo incomplète. Aucun épisode de gel confirmé sur les mois valides."
        )
    elif not groups:
        reason = "Aucun épisode ne dispose de deux images suffisamment proches et dégagées."
    season = dict(
        year=year,
        mask_year=year - 2,
        incomplete_months=missing,
        frost_dates=dates,
        weather_available=stamp,
        episodes=events,
        reason=reason,
    )
    return season, dict(
        year=year,
        department=code,
        region=site["region"],
        station=station,
        weather_available=stamp,
        missing=missing,
        dates=dates,
        groups=groups,
    )


def observe() -> tuple[list[Data], list[Data]]:
    source = wine_calendar.report()
    sites = []
    signals = []
    with ZipFile(wine_calendar.SNAPSHOT) as src, ZipFile(frost_parcels.SNAPSHOT) as ids:
        records, weather = [
            json.loads(fields._verified(src, k, source["files"][k]))
            for k in ("observations.json", "weather.json")
        ]
        for s in source["sites"]:
            if not s["vineyard"]:
                continue
            seasons = []
            for year in YEARS:
                season, signal = _season(src, ids, s, records[f"{s['code']}-{year}"], weather)
                seasons.append(season)
                signals.append(signal)
            sites.append({k: v for k, v in s.items() if k != "seasons"} | dict(seasons=seasons))
    return sites, signals


def controls(sites: list[Data]) -> None:
    """Retrospective seasonal controls, kept out of all prediction inputs."""
    source = wine_calendar.report()
    with ZipFile(wine_calendar.SNAPSHOT) as z:
        records, weather = [
            json.loads(fields._verified(z, k, source["files"][k]))
            for k in ("observations.json", "weather.json")
        ]
        for site in sites:
            code = site["code"]
            by_window = {}
            for year in YEARS:
                for window in records[f"{code}-{year}"]["windows"]:
                    if not window["shots"]:
                        continue
                    mask = _mask(z, window)
                    by_window[year, window["position"]] = (window, _grids(z, window, mask, year))
            for r in site["seasons"]:
                for e in r["episodes"]:
                    for p in e["pairs"]:
                        p["controls"] = []
                        _, maps = by_window[r["year"], p["position"]]
                        for y in YEARS:
                            slot = by_window.get((y, p["position"]))
                            if not slot or y == r["year"]:
                                continue
                            w, other = slot
                            if w["crs"] != p["crs"] or w["transform"] != p["transform"]:
                                raise ValueError("Grilles témoins décalées.")
                            comparison = fp.reference(
                                p,
                                y,
                                weather[f"{site['station']}-{y}"]["months"],
                                w["shots"],
                                other,
                                maps[p["before"]["key"]],
                                maps[p["after"]["key"]],
                            )
                            if comparison:
                                p["controls"].append(comparison)
