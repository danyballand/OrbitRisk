"""Reproduce the May SYNOP samples used for July hindcasts, without network at read time.

Météo-France archive and documentation: https://www.data.gouv.fr/datasets/archive-synop-omm
The parameter t is in kelvin at 00, 03, …, 21 UTC. The extrema below are sampled
values. No interpolation or nearest-station substitution after May 2018.
"""

import argparse
import csv
import gzip
import hashlib
import os
from collections import Counter
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import fsum
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import urlopen

from pyproj import Geod

from orbitrisk.catalog.parcel_sites import SITES, YEARS

ROOT = Path(
    os.getenv("ORBITRISK_WEATHER_CACHE", "~/Library/Caches/OrbitRisk/dated-weather")
).expanduser()
ARCHIVE = "https://donneespubliques.meteofrance.fr/donnees_libres/Txt/Synop/Archive/"
ISD = "https://www.ncei.noaa.gov/pub/data/noaa/2018/"
EXPECTED = 31 * 8
SCHEDULE = {f"{d:02d}{h:02d}" for d in range(1, 32) for h in range(0, 24, 3)}
Samples = dict[str, float | None]
Data = dict[str, Any]

# Each file's Last-Modified is 31 May at 21:10 UTC. Pin the seconds and exact bytes.
EDITIONS = {
    2018: (8, "815cc82be9bb5b72743a4d10ddb87af9e95d465b7ecd83c116745655da890fbd"),
    2019: (10, "45075b4aee982479e14513f145ab3dcf0d93b0ae9630e22188f01f15768e75a0"),
    2020: (10, "643f73303424459dbc4e8c078611eb8c13b5813f9ca9c6138dd2ec9b0c5d89af"),
    2021: (12, "b5caa5cbf5237aff0f9310dbebaefce7e2dc8bb90b72bef3318ff9e6ecb081aa"),
    2022: (17, "022b4705604bf78ef4574479b1d923c165eb7bdb7ded76943f51b127f02d733d"),
    2023: (18, "c8df3c5c045e5ebf53b7a2a33aaed38c5bc2fe8105ab8d962dabdee4c0196de3"),
    2024: (4, "cedc6c8d8d7916783214f41d78761f428f58a17d99b16112497226c369f55cfa"),
    2025: (4, "dd5bbcbdeb275e8f09eb7fddd40672bc024b1aeaff158bc8e1aca2204b961d66"),
}

# Station ID, display name, longitude and latitude. NOAA ISD 2018, first record,
# columns 35–41 and 29–34 respectively in thousandths of a degree.
STATIONS: dict[str, tuple[str, float, float]] = {
    "07005": ("ABBEVILLE", 1.833, 50.133),
    "07015": ("LILLE-LESQUIN", 3.1, 50.567),
    "07020": ("PTE DE LA HAGUE", -1.933, 49.717),
    "07027": ("CAEN-CARPIQUET", -0.45, 49.183),
    "07037": ("ROUEN-BOOS", 1.183, 49.383),
    "07072": ("REIMS-PRUNAY", 4.15, 49.217),
    "07110": ("BREST-GUIPAVAS", -4.417, 48.45),
    "07117": ("PLOUMANAC'H", -3.467, 48.833),
    "07130": ("RENNES-ST JACQUES", -1.733, 48.067),
    "07139": ("ALENCON", 0.117, 48.45),
    "07149": ("ORLY", 2.383, 48.717),
    "07168": ("TROYES-BARBEREY", 4.017, 48.333),
    "07181": ("NANCY-OCHEY", 5.967, 48.583),
    "07190": ("STRASBOURG-ENTZHEIM", 7.633, 48.55),
    "07207": ("BELLE ILE-LE TALUT", -3.218, 47.3),
    "07222": ("NANTES-BOUGUENAIS", -1.6, 47.15),
    "07240": ("TOURS", 0.733, 47.45),
    "07255": ("BOURGES", 2.367, 47.067),
    "07280": ("DIJON-LONGVIC", 5.083, 47.267),
    "07299": ("BALE-MULHOUSE", 7.517, 47.617),
    "07314": ("PTE DE CHASSIRON", -1.417, 46.05),
    "07335": ("POITIERS-BIARD", 0.317, 46.6),
    "07434": ("LIMOGES-BELLEGARDE", 1.183, 45.867),
    "07460": ("CLERMONT-FD", 3.167, 45.783),
    "07471": ("LE PUY-LOUDES", 3.767, 45.083),
    "07481": ("LYON-ST EXUPERY", 5.083, 45.733),
    "07510": ("BORDEAUX-MERIGNAC", -0.683, 44.833),
    "07535": ("GOURDON", 1.4, 44.75),
    "07558": ("MILLAU", 3.017, 44.117),
    "07577": ("MONTELIMAR", 4.733, 44.583),
    "07591": ("EMBRUN", 6.5, 44.567),
    "07607": ("MONT-DE-MARSAN", -0.5, 43.917),
    "07621": ("TARBES-OSSUN", 0.0, 43.183),
    "07627": ("ST GIRONS", 1.1, 43.0),
    "07630": ("TOULOUSE-BLAGNAC", 1.367, 43.633),
    "07643": ("MONTPELLIER", 3.967, 43.583),
    "07650": ("MARIGNANE", 5.217, 43.433),
    "07661": ("CAP CEPET", 5.933, 43.083),
    "07690": ("NICE", 7.2, 43.65),
    "07747": ("PERPIGNAN", 2.867, 42.733),
    "07761": ("AJACCIO", 8.8, 41.917),
    "07790": ("BASTIA", 9.483, 42.55),
}


def _read(year: int, *, fetch: bool = False, refresh: bool = False) -> tuple[bytes, Data]:
    seconds, digest = EDITIONS[year]
    modified = datetime(year, 5, 31, 21, 10, seconds, tzinfo=UTC)
    path = ROOT / f"synop.{year}05.csv.gz"
    url = ARCHIVE + path.name
    download = refresh or (fetch and not path.exists())
    if download:
        with urlopen(url, timeout=30) as response:
            stamp = response.headers.get("Last-Modified")
            if not stamp or parsedate_to_datetime(stamp) != modified:
                raise ValueError(f"Édition SYNOP non datée ou modifiée pour {year}.")
            raw = bytes(response.read(2_000_001))
    else:
        raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Empreinte SYNOP incorrecte pour {year}.")
    if download:
        ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            tmp.write(raw)
        Path(tmp.name).replace(path)
    end = datetime(year, 5, 31, 21, tzinfo=UTC)
    return raw, dict(
        url=url,
        sha256=digest,
        modified=modified.isoformat(),
        observed_through=end.isoformat(),
        available=max(end, modified).date().isoformat(),
    )


def _series(raw: bytes, year: int) -> dict[str, Samples]:
    stations: dict[str, Samples] = {}
    for r in csv.DictReader(gzip.decompress(raw).decode().splitlines(), delimiter=";"):
        if not r["numer_sta"].startswith("07"):
            continue
        samples = stations.setdefault(r["numer_sta"], {})
        stamp = r["date"]
        slot = stamp[6:10]
        if slot not in SCHEDULE or stamp != f"{year}05{slot}0000" or slot in samples:
            raise ValueError(f"Créneau SYNOP invalide ou dupliqué en mai {year}.")
        try:
            temp = round(float(r["t"]) - 273.15, 3)
        except (TypeError, ValueError):
            temp = None
        samples[slot] = temp if temp is not None and -70 <= temp <= 60 else None
    return stations


def _summary(samples: Samples) -> Data:
    clear = {k: v for k, v in samples.items() if v is not None}
    days = Counter(k[:2] for k in clear)
    hours = Counter(k[2:] for k in clear)
    # Require >= 90% overall, >= 4 readings each day and >= 25 for each UTC hour.
    ok = (
        len(clear) >= 0.9 * EXPECTED
        and len(days) == 31
        and min(days.values()) >= 4
        and len(hours) == 8
        and min(hours.values()) >= 25
    )
    return dict(
        valid=len(clear),
        expected=EXPECTED,
        coverage_pct=round(100 * len(clear) / EXPECTED, 2),
        missing=sorted(SCHEDULE - samples.keys()),
        invalid=sorted(samples.keys() - clear.keys()),
        status="ok" if ok else "insufficient" if clear else "missing",
        temp_c=round(fsum(clear.values()) / len(clear), 6) if ok else None,
        min_c=min(clear.values()) if ok else None,
        max_c=max(clear.values()) if ok else None,
    )


def observations() -> Data:
    """Read the frozen cache. Select sites once from the first May station roster."""
    geod = Geod(ellps="WGS84")
    result: Data = {}
    assignments: dict[str, Data] = {}
    for year in YEARS:
        raw, meta = _read(year)
        stations = _series(raw, year)
        if year == 2018:
            if set(stations) != set(STATIONS):
                raise ValueError("Liste de stations SYNOP de mai 2018 incompatible.")
            for code, (_, lon, lat) in SITES.items():
                distance, station = min(
                    (geod.inv(lon, lat, x, y)[2] / 1000, k) for k, (_, x, y) in STATIONS.items()
                )
                name, x, y = STATIONS[station]
                assignments[code] = dict(
                    station=station,
                    station_name=name,
                    lon=x,
                    lat=y,
                    distance_km=round(distance, 3),
                    station_url=f"{ISD}{station}0-99999-2018.gz",
                    station_available="2020-12-05",
                )
        for code, info in assignments.items():
            result[f"{code}-{year}"] = meta | info | _summary(stations.get(info["station"], {}))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="Valider le cache hors ligne.")
    mode.add_argument("--refresh", action="store_true", help="Recontrôler les éditions en ligne.")
    args = parser.parse_args()
    if not args.verify:
        for year in YEARS:
            _read(year, fetch=True, refresh=args.refresh)
    print(Counter(r["status"] for r in observations().values()))
