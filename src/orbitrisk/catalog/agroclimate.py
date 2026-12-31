"""Rebuild the 1961–2024 French station sample from Météo-France QUOT archives.

Run `python -m orbitrisk.catalog.agroclimate` from the checkout. The 1950–2024
department files can be revised upstream. Keep the cached originals to reproduce
the packaged snapshot and use --check to verify it, including archive hashes.

These are individual stations, not homogenized regional climate series. Published
coordinates do not establish that a station or its equipment never moved. Quality
codes 0 and 1 are validated, 9 passed initial filters only. A season is dropped
if any day lacks an accepted TN, TX or RR. No interpolation or infilling.
"""

import argparse
import csv
import gzip
import hashlib
import json
import math
import shutil
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any
from urllib.request import urlopen

BASE = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT/"
PAGE = "https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes"
OUTPUT = Path(__file__).with_name("meteo_france.json")
CACHE = Path("data/cache/agroclimate")
STATIONS = {
    "35228001": "Dinard",
    "35281001": "Rennes-Saint-Jacques",
    "29075001": "Brest-Guipavas",
    "29082001": "Île de Batz",
    "33281001": "Bordeaux-Mérignac",
    "33504001": "Sauternes",
    "33314005": "Pauillac",
    "33236002": "Cap-Ferret",
    "51230002": "Épernay",
    "51545001": "Sommesous",
    "21473001": "Dijon-Longvic",
    "21527001": "La Rochepot",
    "68205001": "Colmar-Meyenheim",
    "37179001": "Tours",
    "63113001": "Clermont-Ferrand",
    "34154001": "Montpellier-Aéroport",
    "34301002": "Sète",
}

# Each item is (minimum °C, maximum °C, precipitation mm).
Days = dict[date, tuple[float, float, float]]


def season(year: int, days: Days) -> dict[str, int | float]:
    """Summarize 214 distinct days from April through October, frost through May."""
    return {
        "year": year,
        "winkler": round(math.fsum(max(0, (tn + tx) / 2 - 10) for tn, tx, _ in days.values()), 2),
        "hot": sum(tx >= 30 for _, tx, _ in days.values()),
        "frost": sum(day.month <= 5 and tn < 0 for day, (tn, _, _) in days.items()),
        "rain": round(math.fsum(rr for _, _, rr in days.values()), 1),
    }


def read_sites(path: Path, names: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Read only the selected station records, rejecting ambiguous dates and locations."""
    seasons: dict[str, dict[int, Days]] = {key: defaultdict(dict) for key in names}
    coords: dict[str, tuple[float, float]] = {}
    with gzip.open(path, "rt", encoding="utf-8-sig") as file:
        fields = next(file).strip().split(";")
        if fields[0] != "NUM_POSTE":
            raise ValueError("Unexpected QUOT station field")
        lines = (line for line in file if line.partition(";")[0] in names)
        for row in csv.DictReader(lines, fieldnames=fields, delimiter=";"):
            key = row["NUM_POSTE"]
            day = date.fromisoformat(row["AAAAMMJJ"])
            if not (1961 <= day.year <= 2024 and 4 <= day.month <= 10):
                continue
            if any(not row[k] or row["Q" + k] not in {"0", "1", "9"} for k in ("TN", "TX", "RR")):
                continue
            tn, tx, rr = float(row["TN"]), float(row["TX"]), float(row["RR"])
            if not all(map(math.isfinite, (tn, tx, rr))) or rr < 0 or tn > tx:
                continue
            lat, lon = float(row["LAT"]), float(row["LON"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError(f"Invalid coordinates for {key}")
            if coords.setdefault(key, (lat, lon)) != (lat, lon):
                raise ValueError(f"Multiple locations for {key}")
            days = seasons[key][day.year]
            if day in days:
                raise ValueError(f"Duplicate observation for {key} on {day}")
            days[day] = tn, tx, rr
    result = {}
    for key, name in names.items():
        annual = [
            season(year, days) for year, days in sorted(seasons[key].items()) if len(days) == 214
        ]
        if not annual:
            raise ValueError(f"No complete season for {key}")
        lat, lon = coords[key]
        result[key] = dict(id=key, name=name, lat=lat, lon=lon, annual=annual)
    return result


def build(cache: Path) -> dict[str, Any]:
    cache.mkdir(parents=True, exist_ok=True)
    archives = []
    sites = {}
    for dept in sorted({key[:2] for key in STATIONS}):
        path = cache / f"Q_{dept}_previous-1950-2024_RR-T-Vent.csv.gz"
        url = BASE + path.name
        if not path.exists():
            tmp = path.with_suffix(".part")
            with urlopen(url, timeout=120) as response, tmp.open("wb") as target:
                shutil.copyfileobj(response, target)
            tmp.replace(path)
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        archives.append(dict(url=url, sha256=digest))
        names = {key: name for key, name in STATIONS.items() if key.startswith(dept)}
        sites.update(read_sites(path, names))
    return dict(
        source="Météo-France · Données climatologiques de base quotidiennes · Licence Ouverte 2.0",
        url=PAGE,
        archives=archives,
        sites=[sites[key] for key in STATIONS],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true", help="Compare without replacing the file")
    args = parser.parse_args()
    data = json.dumps(build(args.cache), ensure_ascii=False, indent=1) + "\n"
    if args.check:
        if args.output.read_text(encoding="utf-8") != data:
            parser.error("Station sample or archive hashes differ")
    else:
        args.output.write_text(data, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
