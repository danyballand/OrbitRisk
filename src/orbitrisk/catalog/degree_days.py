"""Daily thermal time from the same verified POWER observations as daily_signals."""

import argparse
import calendar
import gzip
import hashlib
import json
from functools import cache
from math import fsum, isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from orbitrisk.catalog import daily_signals

Data = dict[str, Any]
BASES = (0, 5, 6, 10)
SNAPSHOT = Path(__file__).with_name("degree_days.json.gz")


def monthly(series: Data, year: int, month: int) -> list[float]:
    means = []
    for day in range(1, calendar.monthrange(year, month)[1] + 1):
        key = f"{year:04d}{month:02d}{day:02d}"
        low, high = series["T2M_MIN"][key], series["T2M_MAX"][key]
        if not (isfinite(low) and isfinite(high) and low <= high):
            raise ValueError(f"Températures invalides au {key}.")
        means.append((low + high) / 2)
    return [round(fsum(max(0, t - base) for t in means), 6) for base in BASES]


def decode(raw: bytes) -> Data:
    data: Data = json.loads(raw)
    source = daily_signals.load()
    if (
        data["schema"] != 1
        or data["daily_sha256"] != source["version"]
        or data["bases"] != list(BASES)
        or data["totals"].keys() != source["sources"]["points"].keys()
    ):
        raise ValueError("Édition ou départements incompatibles pour les degrés-jours.")
    for values in data["totals"].values():
        if len(values) != len(daily_signals.YEARS) * len(daily_signals.MONTHS):
            raise ValueError("Couverture thermique incomplète.")
        for row in values:
            if (
                len(row) != len(BASES)
                or any(type(v) not in (int, float) or not isfinite(v) or v < 0 for v in row)
                or row != sorted(row, reverse=True)
            ):
                raise ValueError("Cumul thermique invalide.")
    return dict(**data, version=hashlib.sha256(raw).hexdigest())


@cache
def load() -> Data:
    return decode(gzip.decompress(SNAPSHOT.read_bytes()))


def build(path: Path = SNAPSHOT, *, verify: bool = False) -> None:
    source = daily_signals.load()
    totals = {}
    for code, point in sorted(source["sources"]["points"].items()):
        _, info, series = daily_signals.observations(code, point["lat"], point["lon"])
        if info != point:
            raise ValueError(f"{code} · relevé quotidien différent de l’édition de référence.")
        totals[code] = [
            monthly(series, y, m) for y in daily_signals.YEARS for m in daily_signals.MONTHS
        ]
    payload = dict(schema=1, bases=BASES, daily_sha256=source["version"], totals=totals)
    raw = json.dumps(payload, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    report = decode(raw)
    if verify:
        if raw != gzip.decompress(path.read_bytes()):
            raise ValueError("Écart de degrés-jours avec l’archive.")
    else:
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(gzip.compress(raw, mtime=0))
        Path(tmp.name).chmod(0o644)
        Path(tmp.name).replace(path)
        load.cache_clear()
    print(len(totals), report["version"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    build(verify=parser.parse_args().verify)
