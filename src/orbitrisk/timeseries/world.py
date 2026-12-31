"""Co-located monthly Sentinel-2 and weather samples for the analogue engine."""

import csv
import gzip
import hashlib
import io
import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Self
from urllib.error import HTTPError

from pydantic import Field, field_validator, model_validator

from orbitrisk.timeseries.analogues import Criterion, Model, Parameters, Period

ROOT = Path("data/processed/world")
FIRST_SCENE = 2018
Progress = Callable[[str], None]
Data = dict[str, Any]


class Point(Parameters):
    name: str = Field(min_length=1, max_length=60)
    lat: float = Field(strict=True, ge=-90, le=90)
    lon: float = Field(strict=True, ge=-180, le=180)

    @field_validator("name")
    @classmethod
    def safe_name(cls, value: str) -> str:
        clean = value.strip()
        if not clean or not clean.isprintable() or clean[0] in "=+-@":
            raise ValueError("Nom de site invalide.")
        return clean

    @field_validator("lat", "lon")
    @classmethod
    def precision(cls, value: float) -> float:
        return round(value, 4)


class Study(Parameters):
    sites: list[Point] = Field(min_length=1, max_length=6)
    start: int = Field(strict=True, ge=1981, le=2025)
    end: int = Field(strict=True, ge=1981, le=2025)
    month: Annotated[int, Field(strict=True, ge=1, le=12)] | None = None

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if self.end < self.start:
            raise ValueError("Période inversée.")
        if self.month and self.end < FIRST_SCENE:
            raise ValueError("Les scènes commencent en 2018. Choisissez la météo seule.")
        coords = {(p.lat, (p.lon + 180) % 360) for p in self.sites}
        names = {p.name.casefold() for p in self.sites}
        if len(coords) != len(self.sites) or len(names) != len(self.sites):
            raise ValueError("Choisissez des noms et des coordonnées distincts.")
        return self

    @property
    def scene_years(self) -> range:
        return range(max(FIRST_SCENE, self.start), self.end + 1) if self.month else range(0)


class Cancelled(Exception):
    pass


def quota(error: Exception) -> bool:
    return (isinstance(error, HTTPError) and error.code == 429) or (
        getattr(getattr(error, "response", None), "status_code", None) == 429
    )


def collect(query: Study, update: Callable[[int, str], None]) -> list[Data]:
    from orbitrisk.catalog.world_imagery import scene
    from orbitrisk.catalog.world_weather import weather

    sites: list[Data] = []
    blocked_weather = blocked_satellite = False

    def notify(step: int, name: str) -> Progress:
        return lambda message: update(step, f"{name} · {message}")

    step = 0
    for i, site in enumerate(query.sites):
        step += 1
        progress = notify(step, site.name)
        progress("Météo")
        rows: dict[int, Data] = {
            year: dict(year=year) for year in range(query.start, query.end + 1)
        }
        result = dict(id=f"S{i + 1}", **site.model_dump(), years=list(rows.values()))
        sites.append(result)
        if not blocked_weather:
            try:
                w = weather(site.lat, site.lon, query.start, query.end, progress)
                result["weather"] = {k: w[k] for k in ("url", "sha256", "source")}
                for sample in w["annual"]:
                    rows[sample["year"]]["annual"] = sample
                for sample in w["monthly"]:
                    if sample["month"] == query.month:
                        rows[sample["year"]]["monthly"] = sample
            except Cancelled:
                raise
            except Exception as exc:
                blocked_weather = quota(exc)
                result["weather_error"] = "Série météo indisponible ou incomplète."
        if blocked_weather:
            result["weather_error"] = "Quota NASA POWER atteint."
        if query.month:
            for year in query.scene_years:
                step += 1
                progress = notify(step, site.name)
                progress(f"Sentinel-2 · {year}")
                if not blocked_satellite:
                    try:
                        rows[year]["scene"] = scene(site.lat, site.lon, year, query.month, progress)
                    except Cancelled:
                        raise
                    except Exception as exc:
                        blocked_satellite = quota(exc)
                        rows[year]["scene_error"] = (
                            "Aucune scène exploitable pour ce mois."
                            if isinstance(exc, ValueError)
                            else "Source satellite indisponible."
                        )
                if blocked_satellite:
                    rows[year]["scene_error"] = "Quota satellite atteint."
    return sites


def comparable_window(coverage: dict[str, set[int]]) -> tuple[Period, list[str]] | None:
    """Prefer the largest common cohort, then longest continuous period, then latest."""
    years = sorted(set().union(*coverage.values()))
    best: tuple[int, int, int] | None = None
    selection = None
    for start in years:
        ids = list(coverage)
        for end in range(start, years[-1] + 1):
            ids = [key for key in ids if end in coverage[key]]
            if len(ids) < 2:
                break
            key = len(ids), end - start, end
            if best is None or key > best:
                best = key
                selection = Period(start=start, end=end), ids
    return selection


def dataset(sites: list[Data], month: int | None) -> Data:
    """Carry missing records as blanks, never impute or conflate a month and a year."""
    spec: dict[str, tuple[str, float]] = {
        "temp": ("°C", 5),
        "rain": ("mm", 100 if month else 500),
        "hot": ("j", 10 if month else 40),
        "soil": ("", 0.3),
    }
    if month:
        spec.update(ndvi=("", 0.4), ndmi=("", 0.4))
    suffix = f"_m{month:02d}" if month else ""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "id",
            "name",
            "lat",
            "lon",
            "year",
            *(k + suffix + (f" [{unit}]" if unit else "") for k, (unit, _) in spec.items()),
        ]
    )
    coverage: dict[str, set[int]] = {}
    for site in sites:
        complete = coverage[site["id"]] = set()
        for row in site["years"]:
            year = row["year"]
            if month and year < FIRST_SCENE:
                continue
            measures = row.get("monthly" if month else "annual", {})
            if month:
                measures = {**measures, **row.get("scene", {})}
            values = [measures.get(k) for k in spec]
            if None not in values:
                complete.add(year)
            writer.writerow([site["id"], site["name"], site["lat"], site["lon"], year, *values])
    data: Data = dict(csv_data=out.getvalue(), count=sum(map(len, coverage.values())), included=[])
    window = comparable_window(coverage)
    if window:
        period, ids = window
        model = Model(
            reference=ids[0],
            baseline=period,
            period=period,
            criteria=[
                Criterion(key=k + suffix, weight=25, tolerance=t) for k, (_, t) in spec.items()
            ],
        )
        data.update(model=model.model_dump(), included=ids)
    return data


@contextmanager
def history() -> Iterator[sqlite3.Connection]:
    ROOT.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(ROOT / "studies.sqlite3")
    try:
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS studies "
                "(id TEXT PRIMARY KEY, created TEXT, summary TEXT, payload BLOB)"
            )
            yield db
    finally:
        db.close()


def store(query: Study, sites: list[Data]) -> str:
    payload = json.dumps(
        dict(query=query.model_dump(), sites=sites),
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode()
    key = hashlib.sha256(payload).hexdigest()
    created = datetime.now(UTC).isoformat()
    summary = dict(
        id=key,
        created=created,
        query=query.model_dump(),
        scenes=sum("scene" in y for s in sites for y in s["years"]),
    )
    with history() as db:
        db.execute(
            "INSERT OR REPLACE INTO studies VALUES(?,?,?,?)",
            (key, created, json.dumps(summary), gzip.compress(payload, compresslevel=3)),
        )
    return key


def recent() -> list[Data]:
    with history() as db:
        return [
            json.loads(row[0])
            for row in db.execute("SELECT summary FROM studies ORDER BY created DESC")
        ]


def load(key: str) -> Data | None:
    with history() as db:
        row = db.execute("SELECT payload,created FROM studies WHERE id=?", (key,)).fetchone()
    if not row:
        return None
    payload = gzip.decompress(row[0])
    if hashlib.sha256(payload).hexdigest() != key:
        raise ValueError("Archive locale incohérente.")
    report: Data = json.loads(payload)
    report.update(id=key, created=row[1], annual=dataset(report["sites"], None))
    if report["query"]["month"]:
        report["mixed"] = dataset(report["sites"], report["query"]["month"])
    return report
