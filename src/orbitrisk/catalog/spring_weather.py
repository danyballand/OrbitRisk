"""Spring SYNOP measurements from fixed Phase 34 stations. Offline except for the CLI.

Météo-France defines rrN as the millimetres in the N *preceding* hours and t in K.
https://donneespubliques.meteofrance.fr/client/document/doc_parametres_synop_167.pdf
Temperature extremes are three-hourly samples, not daily extrema or heatwave diagnoses.
"""

import argparse
import csv
import gzip
import hashlib
from calendar import monthrange
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from math import fsum, isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import urlopen

from orbitrisk.catalog import dated_weather as may
from orbitrisk.catalog.parcel_sites import SITES, YEARS

Data = dict[str, Any]
Series = dict[datetime, dict[str, str]]
MONTHS = (3, 4, 5)
HOT_C = 25.0
MIN_RAIN = 0.98
STEP = timedelta(hours=3)

# Month's last day, 21:10 UTC plus these seconds. Pin May in dated_weather only.
EDITIONS = {
    (2018, 3): (9, "ec6fa711f1279f12f841c34ebdc8306c60e433655664daf6e41f17b9f830e338"),
    (2018, 4): (9, "f86b00e1a9b00f4a8e6bf1588efc1016c01ca7f42f639fd9a7b8cbe311268928"),
    (2019, 3): (9, "b1fa9c982faad2288b8de93154012b527138c3f759c1e1ce5e4205207f40bf2e"),
    (2019, 4): (10, "037eda9f81548cc34048db50cf6aad4d978d787407e422d190a25a2ca1df3280"),
    (2020, 3): (12, "a9dc64b120c659639dcc7f6852b83503b525f7b67b4972888801e6cb2cddbb10"),
    (2020, 4): (12, "810b8097cc47b9efaef8177d613955dd9f7a39fce8cf89168d80a0829cf2e4ba"),
    (2021, 3): (13, "822b8dda2b589704adc55047aa33c71504c17b0ce459499398c2da9c7fca4a5f"),
    (2021, 4): (9, "2f0fd26286c4b65a85c1e545beec58c76444cf32a6560e788fe0ad6ccdacf67f"),
    (2022, 3): (16, "d53ed57faa38d703cd1e8a7a3e7f6a290658136fedc51316928fd1e84ab8ad04"),
    (2022, 4): (15, "a1f056b11410d000175ba3f87fd407b91851a33298af20442cd8f25084b34c7b"),
    (2023, 3): (15, "195bccd46f5e56f67b316738d9b430b28bb84bcd2213204d18eb3b05c47ead37"),
    (2023, 4): (18, "223b596ebc9e2ca1b3915569c60ec185f19ec648ab4b806942169717ca4b2d25"),
    (2024, 3): (7, "231aa8212aaa51f188757b35fd225197c9f5c31be026dc9788a8a71fcdbb7dde"),
    (2024, 4): (5, "488669419244adf1f18fa1a63afacfcd294b9ce454ba4f8bb8b31d412ae25510"),
    (2025, 3): (4, "2238df7c6cf28245d77cbdfbb2cbd5dc57642e595df5ddbfb500e46d12f09b88"),
    (2025, 4): (4, "f5eb3e20c07ed32a8d8a7e32d91415642a50043a5681d6e373abfbbafcad7615"),
}


def _read(year: int, month: int, *, fetch: bool = False) -> tuple[bytes, Data]:
    if month == 5:
        return may._read(year, fetch=fetch)
    second, digest = EDITIONS[year, month]
    last = datetime(year, month, monthrange(year, month)[1], 21, tzinfo=UTC)
    modified = last.replace(minute=10, second=second)
    path = may.ROOT / f"synop.{year}{month:02d}.csv.gz"
    url = may.ARCHIVE + path.name
    download = fetch and not path.exists()
    if download:
        with urlopen(url, timeout=30) as reply:
            stamp = reply.headers.get("Last-Modified")
            if not stamp or parsedate_to_datetime(stamp) != modified:
                raise ValueError(f"Édition SYNOP non datée ou modifiée pour {path.name}.")
            raw = bytes(reply.read(2_000_001))
    else:
        raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Empreinte SYNOP incorrecte pour {path.name}.")
    if download:
        may.ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=may.ROOT, delete=False) as tmp:
            tmp.write(raw)
        Path(tmp.name).replace(path)
    return raw, dict(
        url=url,
        modified=modified.isoformat(),
        available=modified.date().isoformat(),
        sha256=digest,
        observed_through=last.isoformat(),
    )


def _parse(raw: bytes, year: int, month: int, series: dict[str, Series]) -> None:
    begin = datetime(year, month, 1, tzinfo=UTC)
    stamps = {
        (d := begin + STEP * i).strftime("%Y%m%d%H%M%S"): d
        for i in range(monthrange(year, month)[1] * 8)
    }
    for record in csv.DictReader(gzip.decompress(raw).decode().splitlines(), delimiter=";"):
        code = record["numer_sta"]
        if code not in series:
            continue
        stamp = stamps.get(record["date"])
        if stamp is None or stamp in series[code]:
            raise ValueError("Créneau SYNOP invalide ou dupliqué.")
        series[code][stamp] = record


def _number(raw: str | None) -> float | None:
    try:
        v = float(raw) if raw else None
    except ValueError:
        return None
    return v if v is not None and isfinite(v) else None


def _rain(series: Series, start: datetime, slots: int) -> Data:
    """Tile the month with non-overlapping measured totals. Never prorate missing time.

    Minimize missing time, then time covered by a longer total instead of rr3.
    A trace (-0.1) adds no measurable depth but is tracked separately.
    """
    cost = [(0, 0)]
    choices: list[tuple[int, float | None]] = [(0, None)]
    for i in range(1, slots + 1):
        row = series.get(start + i * STEP, {})
        missing, longer = cost[-1]
        best = (missing + 1, longer)
        choice: tuple[int, float | None] = (1, None)
        for width in (1, 2, 4, 8):
            if width > i:
                break
            v = _number(row.get(f"rr{width * 3}"))
            if v is None or (v < 0 and v != -0.1):
                continue
            missing, longer = cost[i - width]
            score = (missing, longer + (width if width > 1 else 0))
            if score < best:
                best, choice = score, (width, v)
        cost.append(best)
        choices.append(choice)
    gaps = []
    alternate = {}
    totals = []
    traces = 0
    i = slots
    while i:
        width, amount = choices[i]
        if amount is None:
            gaps.append((start + i * STEP).isoformat())
        else:
            if width > 1:
                alternate[(start + i * STEP).isoformat()] = width * 3
            if amount == -0.1:
                traces += 1
            else:
                totals.append(amount)
        i -= width
    valid = slots - len(gaps)
    return dict(
        rain_mm=round(fsum(totals), 3) if valid >= MIN_RAIN * slots else None,
        rain_complete=not gaps,
        rain_coverage_pct=round(100 * valid / slots, 2),
        rain_slots=slots,
        rain_valid=valid,
        rain_gaps=sorted(gaps),
        rain_traces=traces,
        rain_longer_hours=alternate,
        rain_through=(start + slots * STEP).isoformat(),
    )


def _spell(dates: list[str]) -> int:
    longest = run = 0
    previous = None
    for iso in dates:
        day = date.fromisoformat(iso)
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        previous = day
        longest = max(run, longest)
    return longest


def _month(series: Series, year: int, month: int, *, last_month: int = 5) -> Data:
    start = datetime(year, month, 1, tzinfo=UTC)
    days = monthrange(year, month)[1]
    temperatures = {}
    missing = []
    for i in range(days * 8):
        stamp = start + i * STEP
        t = _number(series.get(stamp, {}).get("t"))
        if t is None or not -70 <= t - 273.15 <= 60:
            missing.append(stamp.isoformat())
        else:
            temperatures[stamp] = round(t - 273.15, 3)
    daily = Counter(t.day for t in temperatures)
    hourly = Counter(t.hour for t in temperatures)
    n = len(temperatures)
    ok = (
        n >= 0.9 * days * 8
        and len(daily) == days
        and min(daily.values()) >= 4
        and len(hourly) == 8
        and min(hourly.values()) >= 25
    )
    frost = sorted({d.date().isoformat() for d, v in temperatures.items() if v < 0})
    hot = sorted({d.date().isoformat() for d, v in temperatures.items() if v >= HOT_C})
    # The final month ends at 21 UTC. Earlier months include the next 00 UTC report.
    rain = _rain(series, start, days * 8 - int(month == last_month))
    return dict(
        year=year,
        month=month,
        **rain,
        temp_c=round(fsum(temperatures.values()) / n, 6) if ok else None,
        temp_valid=n,
        temp_slots=days * 8,
        temp_gaps=missing,
        temp_coverage_pct=round(100 * n / (days * 8), 2),
        frost_dates=frost,
        hot_dates=hot,
        frost_days=len(frost) if ok else None,
        hot_days=len(hot) if ok else None,
        hot_spell=_spell(hot) if ok else None,
    )


def _season(months: list[Data], *, expected: tuple[int, ...] = MONTHS) -> Data:
    if [m["month"] for m in months] != list(expected) or len({m["year"] for m in months}) != 1:
        raise ValueError("Les mois attendus doivent être ordonnés et appartenir à la même année.")
    rain_ok = all(m["rain_mm"] is not None for m in months)
    temp_ok = all(m["temp_c"] is not None for m in months)
    valid = sum(m["rain_valid"] for m in months)
    slots = sum(m["rain_slots"] for m in months)
    n = sum(m["temp_valid"] for m in months)
    return dict(
        months=months,
        year=months[0]["year"],
        available=max(m["available"] for m in months),
        rain_mm=round(fsum(m["rain_mm"] for m in months), 3) if rain_ok else None,
        rain_coverage_pct=round(100 * valid / slots, 2),
        rain_valid=valid,
        rain_slots=slots,
        rain_complete=valid == slots,
        rain_traces=sum(m["rain_traces"] for m in months),
        rain_through=months[-1]["rain_through"],
        temp_c=round(fsum(m["temp_valid"] * m["temp_c"] for m in months) / n, 6)
        if temp_ok
        else None,
        temp_coverage_pct=round(100 * n / sum(m["temp_slots"] for m in months), 2),
        frost_days=sum(m["frost_days"] for m in months) if temp_ok else None,
        hot_days=sum(m["hot_days"] for m in months) if temp_ok else None,
        hot_spell=_spell([d for m in months for d in m["hot_dates"]]) if temp_ok else None,
        status="ok" if rain_ok and temp_ok else "insufficient",
    )


def observations() -> Data:
    """Reconstruct spring at the original 18 weather stations with no network calls."""
    baseline = may.observations()
    result = {}
    for year in YEARS:
        refs = {code: baseline[f"{code}-{year}"] for code in SITES}
        series: dict[str, Series] = {r["station"]: {} for r in refs.values()}
        sources = {}
        for m in MONTHS:
            raw, sources[m] = _read(year, m)
            _parse(raw, year, m, series)
        for code, ref in refs.items():
            months = []
            for m in MONTHS:
                row = _month(series[ref["station"]], year, m)
                # The boundary rain total can require the following month's archive.
                editions = [sources[m]] if m == 5 else [sources[m], sources[m + 1]]
                row["available"] = max(
                    ref["station_available"], *(v["available"] for v in editions)
                )
                row["sources"] = editions
                months.append(row)
            if months[-1]["temp_c"] != ref["temp_c"]:
                raise ValueError("Divergence avec la température de mai de la phase 34.")
            station = {
                k: ref[k]
                for k in (
                    "station",
                    "station_name",
                    "distance_km",
                    "lon",
                    "lat",
                    "station_url",
                    "station_available",
                )
            }
            result[f"{code}-{year}"] = station | _season(months)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Vérifier les observations hors ligne.")
    if not cli.parse_args().verify:
        for y in YEARS:
            for month in MONTHS:
                _read(y, month, fetch=True)
    print(Counter(r["status"] for r in observations().values()))
