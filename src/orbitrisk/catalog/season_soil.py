"""Spring surface moisture from ESA CCI and independently modelled TerraClimate stock."""

import argparse
import gzip
import hashlib
import json
import re
from calendar import monthrange
from datetime import date
from functools import cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import urlopen

import numpy as np
import shapely
from numpy.typing import NDArray

from orbitrisk.catalog import harvest, soil_water, training_weather, training_zones
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
YEARS = range(2014, 2026)
CCI_YEARS = range(2014, 2025)
MONTHS = (3, 4, 5)
SNAPSHOT = Path(__file__).with_name("season_soil.json.gz")
DATASET = "esacci.SOILMOISTURE.day.L3S.SSMV.multi-sensor.multi-platform.COMBINED.v09-2.r1"
BASE = "https://data.cci.ceda.ac.uk/thredds/dodsC/" + DATASET
DOI = "https://doi.org/10.5285/d4e66299f5054129b8076fb7502949e1"
LAT = 51.125 - np.arange(41) * 0.25
LON = -5.375 + np.arange(62) * 0.25
MIN_COVERAGE = 60
MIN_DAYS = 10
MIN_HALF = 3
DIGEST = "456ac87376788cda86315e79ac3863b332c67df5072cbce2f4a580a1fc1cd8f8"


def _url(year: int, month: int) -> str:
    start = (date(year, month, 1) - date(1978, 11, 1)).days
    end = start + monthrange(year, month)[1] - 1
    extent = f"%5B{start}:1:{end}%5D%5B155:1:195%5D%5B698:1:759%5D"
    return f"{BASE}.dods?sm{extent},flag{extent}"


def _read(raw: bytes, year: int, month: int) -> NDArray[np.float64]:
    """Decode DAP2 XDR arrays, checking both grids, field order and every UTC day."""
    header, payload = raw.split(b"Data:\n", 1)
    days = monthrange(year, month)[1]
    expected = f"[time = {days}][lat = {len(LAT)}][lon = {len(LON)}]".encode()
    if (
        DATASET.encode() not in header
        or b"Float32 sm" + expected not in header
        or b"Int16 flag" + expected not in header
        or header.index(b"Float32 sm") > header.index(b"Int16 flag")
    ):
        raise ValueError("Grille ESA CCI incompatible.")
    offset = 0

    def vector(count: int, dtype: str) -> NDArray[np.float64]:
        nonlocal offset
        # The DAP2 server encodes UInt16 and Int16 in 32-bit XDR words.
        lengths = np.frombuffer(payload, dtype=">u4", offset=offset, count=2)
        if not np.all(lengths == count):
            raise ValueError("Taille de vecteur ESA CCI incohérente.")
        array = np.frombuffer(payload, dtype=dtype, count=count, offset=offset + 8)
        offset += 8 + count * 4
        return array.astype(np.float64)

    first = (date(year, month, 1) - date(1970, 1, 1)).days
    grids = []
    for kind in (">f4", ">i4"):
        grids.append(vector(days * LAT.size * LON.size, kind).reshape(days, -1))
        if (
            not np.array_equal(vector(days, ">u4"), np.arange(first, first + days))
            or not np.array_equal(vector(LAT.size, ">f4"), LAT)
            or not np.array_equal(vector(LON.size, ">f4"), LON)
        ):
            raise ValueError("Coordonnées ou dates ESA CCI incompatibles.")
    if offset != len(payload):
        raise ValueError("Données supplémentaires dans le fichier ESA CCI.")
    water, flags = grids
    return np.where((flags == 0) & (water >= 0) & (water <= 1), water, np.nan)


def _aggregate(values: NDArray[np.float64], areas: NDArray[np.float64]) -> Data:
    """Average each day over valid area, then give qualified days equal weight."""
    valid = np.isfinite(values)
    support = (valid * areas).sum(axis=1)
    coverage = 100 * support / areas.sum()
    keep = coverage >= MIN_COVERAGE
    days = int(keep.sum())
    early = int(keep[:15].sum())
    water = None
    if days >= MIN_DAYS and min(early, days - early) >= MIN_HALF:
        totals = (np.where(valid, values, 0) * areas).sum(axis=1)
        water = round(float((totals[keep] / support[keep]).mean()), 6)
    return dict(
        moisture=water,
        moisture_days=days,
        moisture_early=early,
        moisture_coverage=round(float(coverage[keep].mean()), 4) if days else 0.0,
    )


def collect(directory: Path) -> Data:
    """Rebuild the compact summary without shipping the satellite rasters."""
    directory.mkdir(exist_ok=True, parents=True)
    lon, lat = np.meshgrid(LON, LAT)
    cells = shapely.box(lon - 0.125, lat - 0.125, lon + 0.125, lat + 0.125).ravel()
    weights = {
        code: training_weather._weights(zone, cells)
        for code, zone in sorted(training_zones.zones().items())
    }
    sources, rows = [], []
    for year in CCI_YEARS:
        for month in MONTHS:
            url = _url(year, month)
            path = directory / f"{year}-{month:02d}.dods"
            if path.exists():
                raw = path.read_bytes()
            else:
                with urlopen(url, timeout=120) as stream:
                    raw = stream.read(1_000_000)
            values = _read(raw, year, month)
            if not path.exists():
                path.write_bytes(raw)
            sources.append(dict(url=url, sha256=hashlib.sha256(raw).hexdigest()))
            for code, (indices, areas) in weights.items():
                rows.append(
                    dict(code=code, year=year, month=month, **_aggregate(values[:, indices], areas))
                )
    return dict(requests=sources, records=rows, boundaries=training_zones.DIGEST)


def _index(data: Data) -> dict[tuple[str, int, int], Data]:
    expected = {(c, y, m) for c in harvest.DEPARTMENTS for y in CCI_YEARS for m in MONTHS}
    urls = [_url(y, m) for y in CCI_YEARS for m in MONTHS]
    if (
        data["boundaries"] != training_zones.DIGEST
        or [s["url"] for s in data["requests"]] != urls
        or not all(re.fullmatch("[0-9a-f]{64}", s["sha256"]) for s in data["requests"])
    ):
        raise ValueError("Sources ESA CCI incohérentes.")
    index = {}
    for r in data["records"]:
        key = r["code"], r["year"], r["month"]
        if key in index or key not in expected:
            raise ValueError("Mois ou département ESA CCI inconnu ou dupliqué.")
        days, early = r["moisture_days"], r["moisture_early"]
        value, fraction = r["moisture"], r["moisture_coverage"]
        if (
            type(days) is not int
            or type(early) is not int
            or not 0 <= early <= 15
            or not 0 <= days - early <= monthrange(key[1], key[2])[1] - 15
            or type(fraction) not in (int, float)
            or (not MIN_COVERAGE <= fraction <= 100 if days else fraction != 0)
            or (value is not None) != (days >= MIN_DAYS and min(early, days - early) >= MIN_HALF)
            or (value is not None and (type(value) not in (int, float) or not 0 <= value <= 1))
        ):
            raise ValueError("Humidité ou couverture ESA CCI invalide.")
        index[key] = r
    if index.keys() != expected:
        raise ValueError("Série ESA CCI incomplète.")
    return index


@cache
def load() -> Data:
    """One row per fixed boundary and spring month. Never infer a release date."""
    water = soil_water.load()
    raw = gzip.decompress(SNAPSHOT.read_bytes())
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("L’archive ESA CCI a changé.")
    cci = json.loads(raw)
    observations = _index(cci)
    records = []
    for r in water["records"]:
        if r["year"] not in YEARS or r["month"] not in MONTHS:
            continue
        key = r["department"], r["year"], r["month"]
        obs = observations.get(key)
        records.append(
            dict(
                code=key[0],
                year=key[1],
                month=key[2],
                soil_mm=r["soil_mm"],
                coverage=r["coverage"],
                moisture=obs["moisture"] if obs else None,
                moisture_days=obs["moisture_days"] if obs else 0,
                moisture_early=obs["moisture_early"] if obs else 0,
                moisture_coverage=obs["moisture_coverage"] if obs else 0.0,
            )
        )
    meta = dict(
        years=list(YEARS),
        months=list(MONTHS),
        available=None,
        retrospective=True,
        limits="Éditions historiques indisponibles. Analyse rétrospective uniquement.",
        terraclimate=dict(version=water["version"], **water["meta"]),
        esa_cci=dict(
            source="ESA Climate Change Initiative · Soil Moisture CCI COMBINED v09.2",
            citation="Dorigo et al. 2026, CEDA. TU Wien, VanderSat, Planet, CESBIO et EODC.",
            doi=DOI,
            published="2026-04-13",
            version=DIGEST,
            years=list(CCI_YEARS),
            moisture_unit="m³/m³",
            resolution_degrees=0.25,
            method="Micro-ondes de surface. Moyenne pondérée par surface valide puis par jour.",
            min_coverage_pct=MIN_COVERAGE,
            min_days=MIN_DAYS,
            min_days_per_half=MIN_HALF,
            valid_flag=0,
            requests=cci["requests"],
        ),
    )
    report = dict(meta=meta, records=records)
    return dict(**report, version=hashlib.sha256(_json(report)).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("data/cache/training/season-soil"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    snapshot = collect(args.cache)
    _index(snapshot)
    payload = _json(snapshot)
    print(hashlib.sha256(payload).hexdigest())
    with NamedTemporaryFile(dir=args.output.parent, delete=False) as tmp:
        tmp.write(gzip.compress(payload, mtime=0))
    Path(tmp.name).chmod(0o644)
    Path(tmp.name).replace(args.output)
