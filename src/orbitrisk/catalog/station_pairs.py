"""Re-pair the same vineyard footprints under four source combinations."""

import hashlib
import json
from datetime import date
from typing import Any
from zipfile import ZipFile

import numpy as np
from pyproj import Geod

from orbitrisk.catalog import (
    fields,
    frost_extra,
    frost_imagery,
    frost_parcels,
    frost_stations,
    season_metrics,
    wine_calendar,
    wine_frost,
)
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, frost_density, frost_pairs
from orbitrisk.timeseries import wine_calendar as calendar

Data = dict[str, Any]
GEOD = Geod(ellps="WGS84")


def _station(
    record: Data,
    w: Data,
    s: Data,
    weather: Data,
    nearby: Data,
) -> tuple[Data, Data | None]:
    year = record["year"]
    distance = GEOD.inv(w["lon"], w["lat"], s["station_lon"], s["station_lat"])[2] / 1000
    months = weather[f"{s['station']}-{year}"]["months"]
    synop = dict(
        id=s["station"],
        name=s["station_name"],
        lat=s["station_lat"],
        lon=s["station_lon"],
        distance_km=round(distance, 3),
        minima=None,
        frost_dates=[d for m in months if m["frost_days"] is not None for d in m["frost_dates"]],
        missing_months=[m["month"] for m in months if m["frost_days"] is None],
    )
    key = f"{s['code']}-{year}-{w['position']}"
    local = frost_density.local_station(nearby.get(key), year)
    if local:
        d = GEOD.inv(w["lon"], w["lat"], local["lon"], local["lat"])[2] / 1000
        if abs(d - local["distance_km"]) > 0.1:
            raise ValueError(f"{key} · distance au poste météo incompatible.")
        local["distance_km"] = round(d, 3)
    return synop, local


def contrast(
    event: Data,
    first: Data | None,
    last: Data | None,
    grids: dict[str, frost_pairs.Grid],
    pixels: int,
) -> Data:
    """Hold the cells and frost episode fixed while shifting the two acquisition dates."""
    result = dict(
        **event,
        initial=first["id"] if first else None,
        enriched=last["id"] if last else None,
        common=None,
        ndvi=None,
        ndmi=None,
    )
    if first is None or last is None:
        return result
    layers = [grids[p[k]["key"]] for p in (first, last) for k in ("before", "after")]
    clear = np.logical_and.reduce([grid[0] <= 200 for grid in layers])
    count = int(clear.sum())
    result["common"] = count
    if count >= max(season_metrics.MIN_VALID, season_metrics.MIN_COVERAGE * pixels):
        for i, k in enumerate(frost_pairs.NAMES):
            a, b, c, d = [grid[i, clear].astype(np.int16) for grid in layers]
            result[k] = dict(
                initial=round(float((b - a).mean()) / 100, 6),
                enriched=round(float((d - c).mean()) / 100, 6),
            )
    return result


def _window(
    src: ZipFile,
    labels_src: ZipFile,
    out: ZipFile,
    files: dict[str, str],
    code: str,
    year: int,
    w: Data,
    synop: Data,
    local: Data | None,
    stamp: str,
) -> Data:
    pos = w["position"]
    mask = frost_imagery._mask(src, w)
    labels, ids = frost_parcels.read(labels_src, code, year, w, mask)
    maps = frost_imagery._grids(src, w, mask, year)
    extra, layers = frost_extra.read(code, year, w)
    if set(maps) & set(layers) or {a["key"] for a in extra} != set(layers):
        raise ValueError("Grilles supplémentaires manquantes ou dupliquées.")
    for shot in extra:
        grid = layers[shot["key"]]
        day = date.fromisoformat(shot["date"])
        if (
            day.year != year
            or day.month not in frost_density.MONTHS
            or not shot["available"]
            or date.fromisoformat(shot["available"]) < day
            or grid.shape != (2, *mask.shape)
            or not np.all((grid != 255) == mask)
            or (grid[0] <= 200).sum() != shot["valid_pixels"]
        ):
            raise ValueError("Empreinte ou date des images supplémentaires incompatible.")
    maps.update(layers)
    shots = sorted([*w["shots"], *extra], key=lambda s: s["date"])
    if len(set(s["date"] for s in shots)) != len(shots):
        raise ValueError("Dates d'image dupliquées dans une fenêtre.")
    selected: Data = {}
    groups: Data = {}
    timely_ids: Data = {}
    cache: Data = {}
    cutoff = f"{year}-08-01"

    def entry(c: Data) -> Data:
        a, b = c["before"], c["after"]
        key = f"{code}-{year}-{pos}-{a['date']}-{b['date']}"
        if key not in cache:
            metrics = frost_pairs.measure(maps[a["key"]], maps[b["key"]], labels, ids, render=False)
            cache[key] = dict(
                id=key,
                before=a,
                after=b,
                extra=a["key"] in layers or b["key"] in layers,
                available=max(stamp, c["available"]),
                **metrics,
            )
        return dict(cache[key])

    def detail(row: Data) -> None:
        key = f"pairs/{row['id']}.json"
        if key in files:
            return
        a, b = row["before"], row["after"]
        metrics = frost_pairs.measure(maps[a["key"]], maps[b["key"]], labels, ids, render=True)
        body = forecast._json(
            dict(
                **metrics,
                id=row["id"],
                extra=row["extra"],
                before=frost_imagery._shot(a),
                after=frost_imagery._shot(b),
                available=row["available"],
                timely=row["available"] < cutoff,
                position=pos,
                weather_context="synop",
                station_id=synop["id"],
                local_station_id=local["id"] if local else None,
                local_distance_km=local["distance_km"] if local else None,
                local_timely=None,
                local_frost_dates=[d for d in local["frost_dates"] if a["date"] < d < b["date"]]
                if local
                else None,
                distance_km=synop["distance_km"],
                lon=w["lon"],
                lat=w["lat"],
                crs=w["crs"],
                transform=w["transform"],
                department=code,
                year=year,
                mask_year=year - 2,
                frost_dates=[d for d in synop["frost_dates"] if a["date"] < d < b["date"]],
            )
        )
        save(out, key, body)
        files[key] = hashlib.sha256(body).hexdigest()

    by_episode: Data = {}
    for variant in frost_density.VARIANTS:
        nearby = variant in frost_density.LOCAL
        source = local if nearby else synop
        days = source["frost_dates"] if source else []
        stock = shots if variant in frost_density.ENRICHED else w["shots"]
        groups[variant] = []
        by_episode[variant] = {}
        for event in frost_pairs.episodes(days, year):
            options = frost_pairs.candidates(event, stock, maps, w["pixels"])
            # Retain exactly those candidates that can win at a publication cutoff.
            # A lower-ranked candidate published no earlier can never be selected.
            frontier = []
            earliest = None
            for option in options:
                stamp_pair = max(stamp, option["available"])
                if earliest is None or stamp_pair < earliest:
                    frontier.append(entry(option))
                    earliest = stamp_pair
                if nearby:
                    break
            if frontier:
                groups[variant].append(frontier)
                by_episode[variant][event["start"]] = frontier[0]
        if not nearby:
            timely = frost_pairs.select(groups[variant], cutoff)
            timely_ids[variant] = [p["id"] for p in timely]
            for p in timely:
                detail(p)
        selected[variant] = []
        for p in frost_pairs.select(groups[variant]):
            detail(p)
            a, b = p["before"]["date"], p["after"]["date"]
            selected[variant].append(
                dict(
                    **{k: p[k] for k in ("id", "matched", "coverage_pct", "extra", "ndvi", "ndmi")},
                    before=a,
                    after=b,
                    timely=None if nearby else p["available"] < cutoff,
                    frost_dates=[d for d in days if a < d < b],
                )
            )
    contrasts = {}
    for kind, station, old, new in (
        ("synop", synop, "base", "dense"),
        ("local", local, "near", "combined"),
    ):
        contrasts[kind] = [
            contrast(
                event,
                by_episode[old].get(event["start"]),
                by_episode[new].get(event["start"]),
                maps,
                w["pixels"],
            )
            for event in frost_pairs.episodes(station["frost_dates"] if station else [], year)
        ]
    return dict(
        contrasts=contrasts,
        position=pos,
        lon=w["lon"],
        lat=w["lat"],
        synop=synop,
        local=local,
        pixels=w["pixels"],
        groups=groups,
        pairs=selected,
        timely_ids=timely_ids,
        shots=[
            dict(**frost_imagery._shot(s), valid_pixels=s["valid_pixels"], extra=s["key"] in layers)
            for s in shots
        ],
    )


def observe(out: ZipFile, files: dict[str, str]) -> list[Data]:
    source = wine_calendar.report()
    sites = []
    nearby = frost_stations.report()
    with ZipFile(wine_calendar.SNAPSHOT) as src, ZipFile(frost_parcels.SNAPSHOT) as labels_src:
        records, weather = [
            json.loads(fields._verified(src, k, source["files"][k]))
            for k in ("observations.json", "weather.json")
        ]
        for site in source["sites"]:
            if not site["vineyard"]:
                continue
            code = site["code"]
            seasons = []
            for year in frost_imagery.YEARS:
                record = records[f"{code}-{year}"]
                if record["mask_year"] != year - 2 or record["department"] != code:
                    raise ValueError("Masque de vigne incompatible.")
                station = site["station"]
                stamp = calendar.project(weather, station, year, date(year, 8, 1))["available"]
                if not stamp:
                    raise ValueError("Édition SYNOP non datée.")
                windows = []
                for w in record["windows"]:
                    if not w["shots"]:
                        continue
                    synop, local = _station(record, w, site, weather, nearby)
                    windows.append(
                        _window(src, labels_src, out, files, code, year, w, synop, local, stamp)
                    )
                months = weather[f"{station}-{year}"]["months"]
                seasons.append(
                    dict(
                        year=year,
                        mask_year=year - 2,
                        windows=windows,
                        weather_available=stamp,
                        incomplete_months=[m["month"] for m in months if m["frost_days"] is None],
                        frost_dates=[
                            d
                            for m in months
                            if m["frost_days"] is not None
                            for d in m["frost_dates"]
                        ],
                    )
                )
            sites.append({k: v for k, v in site.items() if k != "seasons"} | dict(seasons=seasons))
    return sites


def check_reference(sites: list[Data], summary: Data) -> None:
    old = wine_frost.report()
    if any(
        summary["base"][k] != old["summary"][k]
        for k in ("seasons", "pairs", "matched_seasons", "timely_seasons", "dated", "retrospective")
    ):
        raise ValueError("La référence temporelle de la phase 42 a changé.")
    for new, prior in zip(sites, old["sites"], strict=True):
        if new["code"] != prior["code"]:
            raise ValueError("Départements désalignés.")
        for row, previous in zip(new["seasons"], prior["seasons"], strict=True):
            if (
                row["year"] != previous["year"]
                or row["predictions"]["base"] != previous["predictions"]
            ):
                raise ValueError("Les prévisions initiales ne sont pas reproduites.")
