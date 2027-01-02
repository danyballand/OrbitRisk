"""Rebuild the independent, station-based rainfall control for issue 27."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from pyproj import Geod
from shapely.geometry import shape

from orbitrisk.batch.manifest import load_aoi_batch_manifest
from orbitrisk.batch.requests import resolve_aoi_feature

MANIFEST = Path("examples/rpg_2023_vineyard_candidate_manifest.json")
EARTH = Geod(ellps="WGS84")
YEARS = (2021, 2022, 2023)
DEPARTMENTS = ("11", "30", "33", "34")


def stations(path):
    """Invalid or repeated days invalidate a summer. Never fill gaps with zero."""
    totals = defaultdict(lambda: defaultdict(list))
    locations = {}
    with gzip.open(path, "rb") as stream:
        if next(stream).decode("utf-8-sig").split(";")[:8] != [
            "NUM_POSTE",
            "NOM_USUEL",
            "LAT",
            "LON",
            "ALTI",
            "AAAAMMJJ",
            "RR",
            "QRR",
        ]:
            raise ValueError(f"Unexpected QUOT schema in {path.name}")
        for line in stream:
            fields = line.split(b";", 8)
            day = fields[5]
            if not (b"1991" <= day[:4] <= b"2023" and day[4:6] in (b"07", b"08")):
                continue
            code, name, lat, lon, _, stamp, rain, quality = (s.decode() for s in fields[:8])
            if stamp == "20230831":
                locations[code] = (name, float(lon), float(lat))
            year = date.fromisoformat(stamp).year
            value = float(rain) if rain and quality in {"0", "1"} else float("nan")
            totals[code][year].append((stamp, value))
    for code, (name, lon, lat) in locations.items():
        sums = {}
        for year, rows in totals[code].items():
            if len(rows) == len(dict(rows)) == 62 and all(
                np.isfinite(v) and v >= 0 for _, v in rows
            ):
                sums[year] = round(sum(v for _, v in rows), 1)
        if all(y in sums for y in YEARS) and len(sums) - len(YEARS) >= 25:
            daily = {y: [v for _, v in sorted(totals[code][y])] for y in sums}
            yield code, dict(name=name, longitude=lon, latitude=lat, mm=sums, daily=daily)


def closest(centroid, catalog):
    distances = [
        (EARTH.inv(centroid.x, centroid.y, s["longitude"], s["latitude"])[2], code)
        for code, s in catalog.items()
    ]
    distance, code = min(distances, default=(float("inf"), None))
    if distance > 30000:
        return None
    return dict(station=code, km=round(distance / 1000, 3))


def build(cache, output):
    sources, catalog = {}, {}
    pinned = json.loads(Path("docs/drought/weather.json").read_bytes())["sources"]
    for dep in DEPARTMENTS:
        filename = f"Q_{dep}_previous-1950-2024_RR-T-Vent.csv.gz"
        path = cache / filename
        if not path.exists():
            sources[dep] = {"error": "missing_file"}
            continue
        record = pinned[dep]
        if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError(f"Archive hash mismatch: {filename}")
        sources[dep] = {k: record[k] for k in ("url", "resource", "sha256", "last_modified")}
        catalog.update(stations(path))
    matches = {}
    for entry in load_aoi_batch_manifest(MANIFEST).aois:
        feature = resolve_aoi_feature(entry, base_dir=MANIFEST.parent)
        centroid = shape(feature.geometry.model_dump()).centroid
        # A missing department might conceal a closer station.
        matches[entry.aoi_id] = (
            None if any("error" in src for src in sources.values()) else closest(centroid, catalog)
        )
    output.mkdir(parents=True, exist_ok=True)
    selected = {m["station"]: catalog[m["station"]] for m in matches.values() if m}
    with (output / "stations.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["station", "name", "longitude", "latitude", "normal_summers"])
        for code, s in sorted(catalog.items()):
            writer.writerow([code, s["name"], s["longitude"], s["latitude"], len(s["mm"]) - 3])
    with (output / "daily_rain.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            ["station", "year", *[f"{m:02d}-{d:02d}" for m in (7, 8) for d in range(1, 32)]]
        )
        for code, s in sorted(selected.items()):
            for y, days in sorted(s.pop("daily").items()):
                writer.writerow([code, y, *days])
    return dict(sources=sources, matches=matches, stations=selected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    weather = build(args.cache, args.output)
    (args.output / "weather.json").write_text(
        json.dumps(weather, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
