"""Climate and independent satellite measurements over a fixed regional grid."""

import calendar
import gzip
import hashlib
import json
import logging
import math
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple, Self

import numpy as np
import shapely
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pyproj import Transformer
from shapely.geometry import MultiPolygon, mapping
from shapely.geometry.base import BaseGeometry

from orbitrisk.geo.aoi import geometry_from_feature
from orbitrisk.schemas.request import GeoJSONFeature
from orbitrisk.timeseries.world import Cancelled, quota

ROOT = Path("data/processed/atlas")
RESOLUTION = 30
MAX_CELLS = 23000
MIN_COVERAGE = 70
MIN_SAMPLES = 10
Data = dict[str, Any]
Progress = Callable[[int, str], None]
Floats = NDArray[np.float64]
Indices = NDArray[np.int64]


class Extent(NamedTuple):
    west: float
    north: float
    width: int
    height: int


def extent(zone: BaseGeometry) -> Extent:
    w, s, e, n = zone.bounds
    if w < -180 or e > 180 or s < -56.56 or n > 81.53 or max(e - w, n - s) > 6 + 1e-10:
        raise ValueError(
            "Limites de la zone dépassées. Maximum 6° par axe, de 56,56° S à 81,53° N."
        )
    # A vertex on an exact grid line can round a few ulps into its neighbour.
    left, bottom = (math.floor(round(v * RESOLUTION, 10)) for v in (w, s))
    right, top = (math.ceil(round(v * RESOLUTION, 10)) for v in (e, n))
    if right <= left or top <= bottom:
        raise ValueError("Surface trop petite pour être analysée.")
    if (right - left) * (top - bottom) > MAX_CELLS:
        raise ValueError("Le rectangle englobant dépasse 23 000 mailles. Réduisez la zone.")
    return Extent(left / RESOLUTION, top / RESOLUTION, right - left, top - bottom)


class Study(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    zone: GeoJSONFeature
    start: int = Field(strict=True, ge=1981, le=2025)
    end: int = Field(strict=True, ge=1981, le=2025)
    land: bool = Field(strict=True, default=True)
    site: bool = Field(strict=True, default=False)

    @model_validator(mode="after")
    def validate_area(self) -> Self:
        self.name = self.name.strip()
        if not self.name or not self.name.isprintable():
            raise ValueError("Nom de territoire invalide.")
        if self.end <= self.start:
            raise ValueError("Choisissez au moins deux années consécutives.")
        try:
            geom = self.geometry()
            if (
                shapely.get_num_coordinates(geom) > 10000
                or geom.has_z
                or not np.isfinite(shapely.get_coordinates(geom)).all()
            ):
                raise ValueError
        except Exception as exc:
            raise ValueError(
                "Contour invalide. Vérifiez le tracé et la limite de 10 000 sommets."
            ) from exc
        extent(geom)
        # Keep the outline only. Do not retain arbitrary user-provided GeoJSON properties.
        self.zone = GeoJSONFeature.model_validate(dict(type="Feature", geometry=mapping(geom)))
        return self

    def geometry(self) -> BaseGeometry:
        return geometry_from_feature(self.zone.model_dump())

    @property
    def satellite_years(self) -> list[int]:
        return list(range(max(self.start, 2017), min(self.end, 2023) + 1)) if self.land else []


def partition(zone: BaseGeometry, frame: Extent) -> tuple[list[Data], Indices, Indices]:
    """Clip the native grid; keep holes and islands, discard zero-area touches."""
    west, north, width, height = frame
    left, top = round(west * RESOLUTION), round(north * RESOLUTION)
    rows, cols = np.indices((height, width), dtype=np.int64)
    x, y = left + cols, top - rows
    boxes = shapely.box(x / RESOLUTION, (y - 1) / RESOLUTION, (x + 1) / RESOLUTION, y / RESOLUTION)
    # Preparing the polygon avoids computing expensive intersections for interior cells.
    shapely.prepare(zone)
    edge = shapely.intersects(zone, boxes) & ~shapely.contains(zone, boxes)
    boxes[~shapely.intersects(zone, boxes)] = None
    boxes[edge] = shapely.intersection(zone, boxes[edge])
    keep = shapely.area(boxes) > 0
    pieces = boxes[keep]
    for idx in np.flatnonzero(shapely.get_type_id(pieces) == 7):
        pieces[idx] = MultiPolygon(
            [part for part in pieces[idx].geoms if part.geom_type == "Polygon"]
        )
    equal_area = Transformer.from_crs(4326, 6933, always_xy=True)
    projected = shapely.transform(
        pieces, lambda xy: np.column_stack(equal_area.transform(xy[:, 0], xy[:, 1]))
    )
    areas = shapely.area(projected) / 1e6
    cells = []
    for i, (piece, km2, col, row) in enumerate(zip(pieces, areas, x[keep], y[keep], strict=True)):
        pt = piece.representative_point()
        cells.append(
            dict(
                type="Feature",
                geometry=mapping(piece),
                properties=dict(
                    id=i,
                    code=f"{col}:{row}",
                    km2=float(km2),
                    lat=round(pt.y, 6),
                    lon=round(pt.x, 6),
                ),
            )
        )
    if not cells:
        raise ValueError("Aucune surface exploitable dans ce contour.")
    return cells, rows[keep], cols[keep]


def matrix(arr: Floats) -> list[list[float | None]]:
    clean = np.round(arr.astype(np.float64), 3).astype(object)
    clean[~np.isfinite(arr)] = None
    return clean.tolist()  # type: ignore[no-any-return]


def seasons(
    weather: Data, first: int, years: list[int], rows: Indices, cols: Indices, frame: Extent
) -> Data:
    """Season year denotes the year of the last month, even across New Year."""
    north = (round(frame.north * RESOLUTION) - rows) > 0
    output: Data = {}
    weights = np.array(
        [calendar.monthrange(y, m)[1] for y in range(first, years[-1] + 1) for m in range(1, 13)]
    )
    for name in ("solar",) if "solar" in weather else ("rain", "temp", "deficit"):
        data = weather.pop(name)
        if data.shape != (len(weights), frame.height, frame.width):
            raise ValueError("Dimensions TerraClimate inattendues.")
        periods = [("rain", 12)] if name == "rain" else [(name + "_long", 7), (name + "_short", 4)]
        for key, length in periods:
            values = np.full((len(years), len(rows)), np.nan)
            for i, year in enumerate(years):
                origin = (year - first) * 12
                if name == "rain":
                    values[i] = data[origin : origin + 12, rows, cols].sum(axis=0, dtype=np.float64)
                    continue
                for mask, start in ((north, origin + 3), (~north, origin - 3)):
                    if not mask.any() or start < 0:
                        continue
                    block = slice(start, start + length)
                    obs = data[block, rows[mask], cols[mask]]
                    values[i, mask] = (
                        np.average(obs, axis=0, weights=weights[block])
                        if name in ("temp", "solar")
                        else obs.sum(axis=0, dtype=np.float64)
                    )
            if name == "solar":
                # Monthly mean flux in W/m² -> mean daily energy in kWh/m²/day.
                values *= 24 / 1000
            output[key] = matrix(values)
    return output


def static_values(
    source: Data, provider: str, keys: tuple[str, ...], rows: Indices, cols: Indices
) -> Data:
    """Apply the coverage mask independently to each provider, preserving diagnostics."""
    coverage = source.pop("coverage")[rows, cols]
    samples = source.pop("samples")[rows, cols]
    valid = (coverage >= MIN_COVERAGE) & (samples >= MIN_SAMPLES)
    if not valid.any():
        return {}
    values = {
        provider + "_coverage": matrix(coverage[None, :])[0],
        provider + "_samples": samples.tolist(),
    }
    for key in keys:
        v = source.pop(key)[rows, cols]
        values[key] = matrix(np.where(valid, v, np.nan)[None, :])[0]
    return values


def enrich(
    zone: BaseGeometry,
    frame: Extent,
    first: int,
    years: list[int],
    rows: Indices,
    cols: Indices,
    progress: Progress,
    layers: Data,
    warnings: list[str],
) -> Data:
    from orbitrisk.catalog import atlas_soil, atlas_terrain, atlas_weather

    site: Data = {"values": {}, "min_coverage": MIN_COVERAGE, "min_samples": MIN_SAMPLES}
    progress(5, "Rayonnement solaire de saison")
    try:
        solar = atlas_weather.solar(*frame, first, years[-1], lambda msg: progress(5, msg))
        series = seasons(solar, first, years, rows, cols, frame)
        if any(v is not None for grid in series.values() for line in grid for v in line):
            site["solar"] = solar
            layers.update(series)
        else:
            warnings.append("Rayonnement solaire absent sur ce territoire.")
    except Cancelled:
        raise
    except Exception:
        logging.getLogger(__name__).exception("Regional solar flux unavailable")
        warnings.append("Rayonnement solaire indisponible. Relancez l’analyse pour réessayer.")
    for step, provider, label, fetch, keys in (
        (6, "terrain", "Relief", atlas_terrain.terrain, ("elevation", "slope", "exposure")),
        (7, "soil", "Sol", atlas_soil.soil, ("ph", "clay", "sand", "silt", "soc")),
    ):
        progress(step, label + " · échantillonnage du territoire")
        try:
            source = fetch(
                zone,
                frame.west,
                frame.north,
                1 / RESOLUTION,
                frame.width,
                frame.height,
                partial(progress, step),
            )
            observations = static_values(source, provider, keys, rows, cols)
            if observations:
                site[provider] = source
                site["values"].update(observations)
            else:
                warnings.append(f"{label} · couverture insuffisante pour ce contour.")
        except Cancelled:
            raise
        except Exception:
            logging.getLogger(__name__).exception("Regional %s unavailable", provider)
            warnings.append(f"{label} indisponible. Relancez l’analyse pour réessayer.")
    return site


def collect(query: Study, progress: Progress) -> Data:
    from orbitrisk.catalog import atlas_land, atlas_weather

    zone = query.geometry()
    frame = extent(zone)
    progress(1, "Découpage des mailles aux limites du territoire")
    cells, rows, cols = partition(zone, frame)
    years = list(range(query.start, query.end + 1))
    first = query.start - int(frame.north - frame.height / RESOLUTION < -1e-8)
    progress(2, f"TerraClimate · {len(cells)} mailles")
    try:
        weather = atlas_weather.grid(*frame, first, query.end, lambda msg: progress(2, msg))
    except Cancelled:
        raise
    except Exception as exc:
        logging.getLogger(__name__).exception("Regional weather unavailable")
        raise ValueError(
            "Quota TerraClimate atteint."
            if quota(exc)
            else "Grille météo indisponible ou incomplète. Réessayez plus tard."
        ) from exc
    progress(3, "Calcul des saisons et des cumuls annuels")
    layers = seasons(weather, first, years, rows, cols, frame)
    if not any(v is not None for line in layers["temp_long"] for v in line):
        raise ValueError("Aucune donnée climatique terrestre pour ce contour.")
    warnings = []
    satellite = None
    dates = query.satellite_years
    if dates:
        progress(4, "Lecture des classifications Sentinel-2")
        try:
            land = atlas_land.land(
                zone,
                frame.west,
                frame.north,
                1 / RESOLUTION,
                frame.width,
                frame.height,
                dates,
                lambda msg: progress(4, msg),
            )
            coverage = land.pop("coverage")[rows, cols]
            samples = land.pop("samples")[rows, cols]
            accepted = (coverage >= MIN_COVERAGE) & (samples >= MIN_SAMPLES)
            observations = {}
            for key in ("crop", "built", "water"):
                array = land.pop(key)[:, rows, cols].copy()
                array[:, ~accepted] = np.nan
                observations[key] = matrix(array)
            if accepted.any():
                layers.update(observations)
                satellite = land
                for cell, rate, count in zip(cells, coverage, samples, strict=True):
                    cell["properties"].update(
                        coverage=round(float(rate), 2) if np.isfinite(rate) else None,
                        samples=int(count),
                    )
            else:
                warnings.append("Couverture satellite insuffisante pour ce contour.")
        except Cancelled:
            raise
        except Exception:
            logging.getLogger(__name__).exception("Regional land cover unavailable")
            warnings.append("Occupation du sol indisponible. Relancez l’analyse pour réessayer.")
    elif query.land:
        warnings.append("Période hors de l’archive satellite 2017–2023.")
    extra: Data = {}
    if query.site:
        site = enrich(zone, frame, first, years, rows, cols, progress, layers, warnings)
        if any(k in site for k in ("soil", "terrain", "solar")):
            extra["site"] = site
    progress(8 if query.site else 5, "Préparation de la carte")
    return dict(
        query=query.model_dump(exclude={"site"} if not query.site else None),
        **extra,
        cells=cells,
        years=years,
        landYears=dates if satellite else [],
        layers=layers,
        weather=weather,
        land=satellite,
        warnings=warnings,
        km2=math.fsum(cell["properties"]["km2"] for cell in cells),
    )


@contextmanager
def archive() -> Iterator[sqlite3.Connection]:
    ROOT.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(ROOT / "atlas.sqlite3")
    try:
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, "
                "created TEXT, summary TEXT, data BLOB)"
            )
            yield db
    finally:
        db.close()


def store(report: Data) -> str:
    query = report["query"]
    raw = json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    key = hashlib.sha256(raw).hexdigest()
    created = datetime.now(UTC).isoformat()
    summary = dict(
        id=key,
        created=created,
        name=query["name"],
        start=query["start"],
        end=query["end"],
        count=len(report["cells"]),
        land=bool(report["land"]),
        site=bool(report.get("site")),
    )
    packed = gzip.compress(raw, compresslevel=3, mtime=0)
    with archive() as db:
        db.execute(
            "INSERT OR REPLACE INTO reports VALUES (?,?,?,?)",
            (key, created, json.dumps(summary), packed),
        )
    return key


def recent() -> list[Data]:
    with archive() as db:
        return [
            json.loads(row[0])
            for row in db.execute("SELECT summary FROM reports ORDER BY created DESC")
        ]


def load(key: str) -> bytes | None:
    with archive() as db:
        row = db.execute("SELECT data FROM reports WHERE id=?", (key,)).fetchone()
    if not row:
        return None
    raw = gzip.decompress(row[0])
    if hashlib.sha256(raw).hexdigest() != key:
        raise ValueError("Archive régionale incohérente.")
    return raw
