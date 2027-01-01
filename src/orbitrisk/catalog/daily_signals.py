"""Reproducible monthly summaries from daily NASA POWER MERRA-2 point series.

Each department is sampled at one interior point. GWETROOT is relative saturation
in the 0–100 cm layer. Hot runs span months but never years.
"""

import argparse
import calendar
import gzip
import hashlib
import json
import math
from functools import cache
from pathlib import Path
from statistics import fmean
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urlencode

from shapely.geometry import Point

from orbitrisk.catalog import harvest, training_zones, world_weather

Data = dict[str, Any]
ROOT = Path("data/cache/daily-signals")
SNAPSHOT = Path(__file__).with_name("daily_signals.json.gz")
UNITS = {"T2M_MIN": "C", "T2M_MAX": "C", "PRECTOTCORR": "mm/day", "GWETROOT": "1"}
YEARS = range(2009, 2026)
MONTHS = range(1, 7)


def _url(lat: float, lon: float) -> str:
    params = dict(
        parameters=",".join(UNITS),
        community="AG",
        longitude=lon,
        latitude=lat,
        start=f"{YEARS.start}0101",
        end=f"{YEARS[-1]}1231",
        format="JSON",
    )
    params["time-standard"] = "UTC"
    return world_weather.URL + urlencode(params, safe=",")


def aggregate(raw: bytes, department: str, lat: float, lon: float) -> list[Data]:
    """Reject missing days, fill values, unexpected units and shifted response locations."""
    data = json.loads(raw)
    header = data["header"]
    x, y = data["geometry"]["coordinates"][:2]
    if not (
        abs(x - lon) <= 0.000501
        and abs(y - lat) <= 0.000501
        and header["time_standard"] == "UTC"
        and "MERRA2" in header["sources"]
        and header["start"] == f"{YEARS.start}0101"
        and header["end"] == f"{YEARS[-1]}1231"
    ):
        raise ValueError(f"{department} · point, période ou source NASA POWER inattendus.")

    dates = {
        (year, month): [
            f"{year}{month:02d}{day:02d}"
            for day in range(1, calendar.monthrange(year, month)[1] + 1)
        ]
        for year in YEARS
        for month in range(1, 13)
    }
    expected = {day for days in dates.values() for day in days}
    series = data["properties"]["parameter"]
    for key, unit in UNITS.items():
        field = series[key]
        if data["parameters"][key]["units"] != unit or field.keys() != expected:
            raise ValueError(f"{department} · unité ou calendrier NASA POWER invalide pour {key}.")
        for day, v in field.items():
            if (
                type(v) not in (int, float)
                or not math.isfinite(v)
                or v == header["fill_value"]
                or (key == "GWETROOT" and not 0 <= v <= 1)
                or (key == "PRECTOTCORR" and v < 0)
            ):
                raise ValueError(f"{department} · {key} absent ou invalide au {day}.")
    low, high = series["T2M_MIN"], series["T2M_MAX"]
    if any(low[d] > high[d] for d in expected):
        raise ValueError(f"{department} · températures minimales et maximales incohérentes.")

    rows = []
    for year in YEARS:
        current = longest = 0
        for month in MONTHS:
            days = dates[year, month]
            for day in days:
                current = current + 1 if high[day] >= 30 else 0
                longest = max(longest, current)
            rows.append(
                dict(
                    department=department,
                    year=year,
                    month=month,
                    soil=round(fmean(series["GWETROOT"][d] for d in days), 6),
                    frost=sum(low[d] < 0 for d in days),
                    hot=sum(high[d] >= 30 for d in days),
                    heavy_rain=sum(series["PRECTOTCORR"][d] >= 20 for d in days),
                    hot_streak=longest,
                )
            )
    return rows


def observations(code: str, lat: float, lon: float) -> tuple[list[Data], Data, Data]:
    url = _url(lat, lon)
    key = hashlib.sha256(url.encode()).hexdigest()
    cached = next(ROOT.glob(f"{key}-*.json.gz"), None)
    if cached:
        raw = gzip.decompress(cached.read_bytes())
    else:
        with world_weather.LOCK:
            raw = world_weather._download(url, lambda _: None)
    sha256 = hashlib.sha256(raw).hexdigest()
    target = ROOT / f"{key}-{sha256}.json.gz"
    if cached and cached != target:
        raise ValueError(f"{code} · empreinte du cache NASA POWER incorrecte.")
    try:
        rows = aggregate(raw, code, lat, lon)
    except (KeyError, TypeError, IndexError, json.JSONDecodeError) as exc:
        raise ValueError(f"{code} · réponse NASA POWER illisible ou incomplète.") from exc
    if not cached:
        ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            tmp.write(gzip.compress(raw, mtime=0))
        Path(tmp.name).replace(target)
    # POWER includes varying request durations. Pin the data, not its service time.
    content = json.loads(raw)
    content.pop("times", None)
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    return rows, dict(lat=lat, lon=lon, url=url, sha256=digest), content["properties"]["parameter"]


def _collect(code: str, lat: float, lon: float) -> tuple[list[Data], Data]:
    rows, source, _ = observations(code, lat, lon)
    return rows, source


def decode(raw: bytes) -> Data:
    data: Data = json.loads(raw)
    sources = data["sources"]
    if (
        data["schema"] != 1
        or sources["boundaries_sha256"] != training_zones.DIGEST
        or sources["points"].keys() != harvest.DEPARTMENTS
        or sources["units"] != UNITS
    ):
        raise ValueError("Édition ou couverture géographique NASA POWER incompatible.")
    for code, point in sources["points"].items():
        if point["url"] != _url(point["lat"], point["lon"]):
            raise ValueError(f"{code} · coordonnées et requête NASA POWER incompatibles.")
    expected = {(c, y, m) for c in harvest.DEPARTMENTS for y in YEARS for m in MONTHS}
    for r in data["rows"]:
        key = (r["department"], r["year"], r["month"])
        if type(r["year"]) is not int or type(r["month"]) is not int or key not in expected:
            raise ValueError(f"Clé NASA POWER invalide ou dupliquée {key}.")
        expected.remove(key)
        days = calendar.monthrange(r["year"], r["month"])[1]
        if (
            type(r["soil"]) not in (int, float)
            or not 0 <= r["soil"] <= 1
            or any(
                type(r[k]) is not int or not 0 <= r[k] <= days
                for k in ("frost", "hot", "heavy_rain")
            )
            or type(r["hot_streak"]) is not int
            or not int(r["hot"] > 0) <= r["hot_streak"] <= (r["month"] - 1) * 31 + r["hot"]
        ):
            raise ValueError(f"Mesure NASA POWER invalide pour {key}.")
    if expected:
        raise ValueError("Mois absents du relevé NASA POWER.")
    return dict(**data, version=hashlib.sha256(raw).hexdigest())


@cache
def load() -> Data:
    return decode(gzip.decompress(SNAPSHOT.read_bytes()))


def build(path: Path = SNAPSHOT, *, verify: bool = False) -> None:
    points = {}
    rows = []
    for code, zone in sorted(training_zones.zones().items()):
        p = zone.representative_point()
        lat, lon = round(p.y, 5), round(p.x, 5)
        if not zone.contains(Point(lon, lat)):
            raise ValueError(f"{code} · point météo hors département.")
        observations, points[code] = _collect(code, lat, lon)
        rows.extend(observations)
    sources = dict(
        name="NASA POWER · MERRA-2",
        url="https://power.larc.nasa.gov/docs/services/api/temporal/daily/",
        soil="https://gmao.gsfc.nasa.gov/gmao-products/merra-2/faq_merra-2/",
        boundaries_sha256=training_zones.DIGEST,
        boundaries_url=training_zones.URL,
        sampling="Un point intérieur par département, jours UTC, janvier à juin.",
        thresholds="Tmin < 0 °C, Tmax ≥ 30 °C, pluie ≥ 20 mm par jour.",
        hot_streak="Maximum de jours chauds consécutifs depuis janvier inclus.",
        sha256_scope="JSON sans times, clés triées, séparateurs compacts, ensure_ascii=True.",
        units=UNITS,
        points=points,
    )
    raw = json.dumps(
        dict(schema=1, sources=sources, rows=rows),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    report = decode(raw)
    if verify:
        if raw != gzip.decompress(path.read_bytes()):
            raise ValueError("Le relevé NASA POWER diffère de l’édition embarquée.")
    else:
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(gzip.compress(raw, mtime=0))
        Path(tmp.name).chmod(0o644)
        Path(tmp.name).replace(path)
        load.cache_clear()
    print(report["version"], len(rows), path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    build(verify=parser.parse_args().verify)
