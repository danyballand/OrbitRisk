"""Pinned environmental observations joined by INSEE department, never by display name."""

import argparse
import gzip
import hashlib
import json
import math
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from orbitrisk.catalog import harvest, training_zones

SNAPSHOT = Path(__file__).with_name("training.json.gz")
YEARS = range(2009, 2026)
MONTHS = {"weather": 12, "ndvi": 6, "soil": 0, "terrain": 0}
FIELDS = {
    "weather": ("temp", "rain", "deficit", "solar"),
    "ndvi": ("ndvi",),
    "soil": ("ph", "clay", "sand", "silt", "soc"),
    "terrain": ("elevation", "slope", "exposure"),
}
Data = dict[str, Any]
Key = tuple[str, int, int]


@dataclass(frozen=True)
class Archive:
    tables: dict[str, dict[Key, Data]]
    sources: dict[str, Data]
    version: str


def index(name: str, rows: list[Data]) -> dict[Key, Data]:
    """The rectangular index is complete even if the underlying measures are null."""
    result: dict[Key, Data] = {}
    months = MONTHS[name]
    for row in rows:
        code = row["department"]
        year, month = row.get("year", 0), row.get("month", 0)
        key = (code, year, month)
        if (
            code not in harvest.DEPARTMENTS
            or key in result
            or type(year) is not int
            or type(month) is not int
            or (months and (year not in YEARS or not 1 <= month <= months))
            or (not months and (month or year))
        ):
            raise ValueError(f"{name} · clé invalide ou dupliquée {key}")
        for field in (*FIELDS[name], "coverage"):
            v = row[field]
            if v is not None and (type(v) not in (int, float) or not math.isfinite(v)):
                raise ValueError(f"{name} · mesure invalide {field}")
        coverage = row["coverage"]
        if coverage is not None and not 0 <= coverage <= 100:
            raise ValueError(f"{name} · couverture invalide")
        if name != "weather" and (type(row["samples"]) is not int or row["samples"] < 0):
            raise ValueError(f"{name} · effectif invalide")
        if name == "ndvi" and row["ndvi"] is not None and not -1 <= row["ndvi"] <= 1:
            raise ValueError("NDVI hors limites")
        if name == "ndvi":
            delta, pct, n = row["delta"], row["pair_coverage"], row["pair_samples"]
            if (
                type(n) is not int
                or not 0 <= n <= row["samples"]
                or (delta is not None and (type(delta) not in (int, float) or not -2 <= delta <= 2))
                or (pct is not None and (type(pct) not in (int, float) or not 0 <= pct <= 100))
                or (month == 1 and (pct is not None or n))
                or bool(n) != (delta is not None)
                or (n and not pct)
            ):
                raise ValueError("Paire NDVI invalide")
        result[key] = row
    if len(result) != len(harvest.DEPARTMENTS) * (months * len(YEARS) if months else 1):
        raise ValueError(f"{name} · grille départementale incomplète")
    return result


def decode(raw: bytes) -> Archive:
    doc = json.loads(raw)
    if doc["boundaries"]["sha256"] != training_zones.DIGEST:
        raise ValueError("Contours départementaux incompatibles.")
    sources = {"boundaries": doc["boundaries"]}
    tables = {}
    for name in MONTHS:
        tables[name] = index(name, doc[name]["records"])
        sources[name] = doc[name]["meta"]
    return Archive(tables, sources, hashlib.sha256(raw).hexdigest())


@cache
def load() -> Archive:
    return decode(gzip.decompress(SNAPSHOT.read_bytes()))


def write_snapshot(layers: dict[str, Data], output: Path) -> None:
    doc = dict(
        boundaries=dict(
            source="Etalab 2025 · 1 km · ODbL", url=training_zones.URL, sha256=training_zones.DIGEST
        ),
        **layers,
    )
    raw = json.dumps(
        doc, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()
    archive = decode(raw)
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        tmp.write(gzip.compress(raw, compresslevel=7, mtime=0))
    Path(tmp.name).chmod(0o644)
    Path(tmp.name).replace(output)
    print(archive.version, output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SNAPSHOT)
    args = parser.parse_args()
    from orbitrisk.catalog import training_ndvi, training_soil, training_terrain, training_weather

    zones = training_zones.zones()
    layers = {}
    for key, provider in (
        ("weather", training_weather),
        ("soil", training_soil),
        ("terrain", training_terrain),
        ("ndvi", training_ndvi),
    ):
        print(key, flush=True)
        layers[key] = provider.collect(zones)
    write_snapshot(layers, args.output)


if __name__ == "__main__":
    main()
