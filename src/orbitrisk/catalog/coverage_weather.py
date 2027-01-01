"""Reconstruct spring at all 42 fixed stations, retaining the versions of the observations.

Only the CLI can fetch missing Météo-France archives. Station locations are from the
2018 NOAA ISD edition used in phases 34 and 35. They became available in December 2020.
"""

import argparse
import csv
import gzip
import hashlib
from calendar import monthrange
from collections import Counter
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from io import StringIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import urlopen

from orbitrisk.catalog import dated_weather as may
from orbitrisk.catalog import spring_weather as spring

Data = dict[str, Any]
YEARS = tuple(range(2014, 2026))
STATION_AVAILABLE = "2020-12-05"

# HTTP Last-Modified (UTC), not the last measurement. The 2014 and 2015
# archives were modified well after their respective spring campaigns.
EDITIONS = {
    (2014, 3): (
        "2015-03-03T13:34:28+00:00",
        "c54fd7050d35392ba4da06268963825a7d2b9ed31922421678f72435a10dc32b",
    ),
    (2014, 4): (
        "2015-03-03T13:25:58+00:00",
        "4b9b8023cedfba10ab8d05886286b2d9eddf12631320f10a12e0ac671857ad31",
    ),
    (2014, 5): (
        "2015-03-03T13:17:00+00:00",
        "059fd22b767926bcc0ba5fbae4a6d2d9568012821b3240f3ffa9c55ccb956c86",
    ),
    (2015, 3): (
        "2015-11-12T08:42:01+00:00",
        "331e6c17030a099b66c62f1746f8c9785fa724aaa77801a7abcf4fe494d5f52b",
    ),
    (2015, 4): (
        "2015-11-12T08:42:02+00:00",
        "256e83b33f58e322085f11eddcf3c6b27103bd6e157125756bac2ddfb15e8e4d",
    ),
    (2015, 5): (
        "2015-11-12T08:42:04+00:00",
        "943fa14af7797cb7dcb8269f4e042a45cf2f454c97b9f33ac008466ac05ee90e",
    ),
    (2016, 3): (
        "2016-03-31T21:10:15+00:00",
        "cd1987983efaf2d59ae0ad8f64777bb6b97f0e1f8fcb7aba6375d0d530aa80fa",
    ),
    (2016, 4): (
        "2016-04-30T21:10:16+00:00",
        "49bc73d9ccd73596d2acc907977c5394106241e102e24304123874203348eb73",
    ),
    (2016, 5): (
        "2016-05-31T21:10:23+00:00",
        "bbeb8d9ffbce53976f9fbd0c3a0f3a91b09d7157dadb4c8d11ff9928467f921e",
    ),
    (2017, 3): (
        "2017-03-31T21:10:11+00:00",
        "60b17992a3931d6509c8aa10d1615443774cf977a5418170394d3484dd481160",
    ),
    (2017, 4): (
        "2017-04-30T21:10:10+00:00",
        "11405b42dc2bdb5ab1161f5c85bafe42a648378d208af85839e2412dfd63cca5",
    ),
    (2017, 5): (
        "2017-05-31T21:10:11+00:00",
        "27ec143aa74e877b5e8a26a67cab895c19b8cf35dfb3488b41917b6b2f3a4417",
    ),
}


def _read(year: int, month: int, *, fetch: bool = False) -> tuple[bytes, Data]:
    if year >= 2018:
        return spring._read(year, month, fetch=fetch)
    return _read_pinned(year, month, *EDITIONS[year, month], fetch=fetch)


def _read_pinned(
    year: int, month: int, edition: str, digest: str, *, fetch: bool
) -> tuple[bytes, Data]:
    modified = datetime.fromisoformat(edition)
    last = datetime(year, month, monthrange(year, month)[1], 21, tzinfo=UTC)
    if modified < last:
        raise ValueError("Édition SYNOP antérieure à la dernière observation.")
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
        modified=edition,
        available=modified.date().isoformat(),
        sha256=digest,
        observed_through=last.isoformat(),
    )


def _deduplicate(raw: bytes) -> tuple[bytes, dict[str, dict[str, list[str]]]]:
    """Keep only values repeated identically in all copies of a station's report.

    43 duplicate times in March 2015 and one in May 2016, all agreeing on
    temperature and rr3. Some longer rain totals are inconsistent or missing.
    Output is checked against the same strict schedule as every other month.
    """
    fields = ("t", "rr3", "rr6", "rr12", "rr24")
    rows: dict[tuple[str, str], dict[str, str]] = {}
    audit: dict[str, dict[str, list[str]]] = {}
    for item in csv.DictReader(gzip.decompress(raw).decode().splitlines(), delimiter=";"):
        code, stamp = item["numer_sta"], item["date"]
        if code not in may.STATIONS:
            continue
        key = code, stamp
        if key not in rows:
            rows[key] = {k: item[k] for k in fields}
            continue
        dropped = audit.setdefault(code, {}).setdefault(stamp, [])
        for k in fields:
            if rows[key][k] != item[k] and k not in dropped:
                rows[key][k] = "mq"
                dropped.append(k)
    output = StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(("numer_sta", "date", *fields))
    for (code, stamp), values in rows.items():
        writer.writerow((code, stamp, *(values[k] for k in fields)))
    return gzip.compress(output.getvalue().encode(), compresslevel=1), audit


def _year(year: int) -> dict[str, Data]:
    series: dict[str, spring.Series] = {station: {} for station in may.STATIONS}
    sources = {}
    duplicates = {}
    for m in spring.MONTHS:
        raw, sources[m] = _read(year, m)
        if (year, m) in ((2015, 3), (2016, 5)):
            raw, duplicates[m] = _deduplicate(raw)
        spring._parse(raw, year, m, series)
    result = {}
    for station, (name, lon, lat) in may.STATIONS.items():
        months = []
        for m in spring.MONTHS:
            row = spring._month(series[station], year, m)
            # The report at 00 UTC on the first of April / May closes the prior month.
            editions = [sources[m]] if m == 5 else [sources[m], sources[m + 1]]
            row["available"] = max(STATION_AVAILABLE, *(v["available"] for v in editions))
            row["sources"] = editions
            if m in duplicates and station in duplicates[m]:
                row["duplicates_dropped_fields"] = duplicates[m][station]
            months.append(row)
        result[f"{station}-{year}"] = spring._season(months) | dict(
            station=station,
            station_name=name,
            lon=lon,
            lat=lat,
            station_url=f"{may.ISD}{station}0-99999-2018.gz",
            station_available=STATION_AVAILABLE,
        )
    return result


def observations() -> dict[str, Data]:
    """Collect all station-years from pinned local files, including insufficient records."""
    return {key: row for year in YEARS for key, row in _year(year).items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Vérifier les observations hors ligne.")
    if not cli.parse_args().verify:
        for y in YEARS:
            for month in spring.MONTHS:
                _read(y, month, fetch=True)
    print(Counter(r["status"] for r in observations().values()))
