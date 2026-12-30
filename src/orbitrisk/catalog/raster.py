"""Small aligned GeoTIFF stacks. Keep source bytes and index only valid pixels."""

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import psycopg
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import Polygon, mapping

from orbitrisk.catalog.ingest import Manifest, Row, initialize, save


def import_frames(db: psycopg.Connection[Any], spec: Manifest, root: Path) -> str:
    digest = hashlib.sha256(spec.model_dump_json(exclude={"files"}).encode())
    rows: list[Row] = []
    frames: dict[date, bytes] = {}
    grid = None
    footprint = None
    total = 0
    byte_count = 0
    for name in sorted(spec.files):
        path = root / name
        day = date.fromisoformat(path.stem)
        if not spec.start_date <= day <= spec.end_date or day in frames:
            raise ValueError("Duplicate or out-of-range raster date")
        byte_count += path.stat().st_size
        if byte_count > 64_000_000 or path.stat().st_size > 16_000_000 or len(frames) >= 500:
            raise ValueError("Raster exceeds pilot size limit")
        raw = path.read_bytes()
        digest.update(day.isoformat().encode() + hashlib.sha256(raw).digest())
        frames[day] = raw
        with MemoryFile(raw) as mem, mem.open(driver="GTiff") as ds:
            total += ds.width * ds.height
            if ds.driver != "GTiff" or ds.count != 1 or not ds.crs or total > 100_000:
                raise ValueError("Expected single-band georeferenced GeoTIFFs, 100000 pixels max")
            current = (ds.crs, ds.transform, ds.width, ds.height)
            if grid and current != grid:
                raise ValueError("Raster grid changed")
            grid = current
            convert = Transformer.from_crs(ds.crs, 4326, always_xy=True)
            transform = ds.transform

            def polygon(
                x: int,
                y: int,
                w: int,
                h: int,
                convert: Transformer = convert,
                transform: Any = transform,
            ) -> dict[str, Any]:
                shape = Polygon(
                    [
                        convert.transform(px, py, errcheck=True)
                        for a, b in [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                        for px, py in [transform * (a, b)]
                    ]
                )
                if not shape.is_valid or shape.bounds[2] - shape.bounds[0] > 180:
                    raise ValueError("Invalid raster extent")
                return dict(mapping(shape))

            footprint = polygon(0, 0, ds.width, ds.height)
            band = ds.read(1, masked=True)
            if np.iscomplexobj(band):
                raise ValueError("Complex bands are unsupported")
            values = band.astype("float64").filled(np.nan) * ds.scales[0] + ds.offsets[0]
            for i, j in np.argwhere(np.isfinite(values)):
                x, y = int(j), int(i)
                props = {"row": y, "column": x, "name": f"Cellule {y + 1} · {x + 1}"}
                rows.append((day, float(values[i, j]), props, polygon(x, y, 1, 1)))
    with db.transaction():
        key = save(db, spec, rows, digest.hexdigest())
        with db.cursor() as cur:
            cur.executemany(
                """INSERT INTO orbitrisk.raster_frame
                VALUES (%s,%s,%s,ST_GeomFromGeoJSON(%s)) ON CONFLICT DO NOTHING""",
                [
                    (int(key.split("-")[1]), day, raw, json.dumps(footprint))
                    for day, raw in frames.items()
                ],
            )
    return key


def rainfall(db: psycopg.Connection[Any], root: Path) -> Path:
    """Annual station totals, averaged within fixed 10 km Lambert-93 cells."""
    sources = db.execute("""SELECT id,sha256 FROM orbitrisk.dataset WHERE topic='precipitation'
        AND territory='33' AND source='Météo-France · MENSQ RR'
        AND start_date='2016-01-01' AND end_date='2025-12-31'
        ORDER BY created_at DESC LIMIT 1""").fetchone()
    if not sources:
        raise ValueError("Run the default climate sync first")
    cells = db.execute(
        """WITH points AS (
        SELECT properties->>'station' AS station, observed_on, value,
        floor(ST_X(ST_Transform(geom,2154))/10000)::int AS x,
        floor(ST_Y(ST_Transform(geom,2154))/10000)::int AS y
        FROM orbitrisk.observation WHERE dataset_id=%s),
        panel AS (SELECT station,x,y FROM points GROUP BY station,x,y
                  HAVING count(DISTINCT observed_on)=120),
        annual AS (SELECT station,x,y,extract(year from observed_on)::int AS yr,
                   sum(value) AS total FROM points JOIN panel USING(station,x,y)
                   GROUP BY station,x,y,yr)
        SELECT x,y,yr,avg(total),count(*) FROM annual GROUP BY x,y,yr ORDER BY yr,y,x""",
        (sources[0],),
    ).fetchall()
    if not cells:
        raise ValueError("No complete station histories")
    left = min(c[0] for c in cells)
    top = max(c[1] for c in cells)
    width = max(c[0] for c in cells) - left + 1
    height = top - min(c[1] for c in cells) + 1
    root.mkdir(exist_ok=True, parents=True)
    names = []
    for year in range(2016, 2026):
        values = np.full((height, width), -9999, dtype="float32")
        for x, y, yr, value, _ in cells:
            if yr == year:
                values[top - y, x - left] = value
        name = f"{year}-01-01.tif"
        names.append(name)
        with MemoryFile() as mem:
            with mem.open(
                driver="GTiff",
                height=height,
                width=width,
                count=1,
                dtype="float32",
                nodata=-9999,
                crs="EPSG:2154",
                transform=from_origin(left * 10000, (top + 1) * 10000, 10000, 10000),
            ) as ds:
                ds.write(values, 1)
                ds.update_tags(source_sha256=sources[1], method="annual_complete_panel_v1")
            (root / name).write_bytes(mem.read())
    path = root / "rain.json"
    path.write_text(
        json.dumps(
            dict(
                kind="raster",
                topic="rain_grid",
                title="Pluie annuelle · stations par maille de 10 km",
                unit="mm",
                territory="33",
                source="Météo-France · OrbitRisk 2016–2025",
                source_url="https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-mensuelles",
                license="LO-2.0",
                start_date="2016-01-01",
                end_date="2025-12-31",
                files=names,
            )
        )
    )
    return path


if __name__ == "__main__":
    with psycopg.connect("") as conn:
        initialize(conn)
        manifest = rainfall(conn, Path("data/processed/rain_grid"))
        print(
            import_frames(
                conn, Manifest.model_validate_json(manifest.read_bytes()), manifest.parent
            )
        )
