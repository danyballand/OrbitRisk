"""Write an offline report with the paired NDVI images and georeferenced model outputs."""

import argparse
import base64
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from pyproj import Transformer
from rasterio.features import rasterize, shapes
from rasterio.io import MemoryFile
from shapely import transform
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import orient

from orbitrisk.catalog import coverage, fields, vineyards
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]


def pictures(data: Data) -> Data:
    images: Data = {}
    for site in data["sites"]:
        for row in site["seasons"]:
            view = row["imagery"]
            if not view:
                continue
            for m in view["months"]:
                for s in m["shots"]:
                    if vineyards.visible(s, row["as_of"]):
                        args = (site["code"], row["year"], m["month"], s["half"])
                        images[s["key"]] = {
                            k: base64.b64encode(vineyards.image(*args, "ndvi", k)).decode()
                            for k in ("zone", "vineyard")
                        }
    return images


def layers(out: Path, data: Data) -> None:
    with ZipFile(coverage.SNAPSHOT) as z:
        digest = coverage.report()["files"]["boundaries.geojson"]
        polygons = json.loads(fields._verified(z, "boundaries.geojson", digest))
    boundaries = {f["id"]: f["geometry"] for f in polygons["features"]}
    rows = vineyards.predictions(data)
    for panel in ("weather", "vineyard"):
        records = [r for r in rows if r["panel"] == panel]
        geoms = boundaries if panel == "weather" else None
        (out / (panel + ".geojson")).write_bytes(coverage._layer(records, "department", geoms))


def _project(projection: Transformer, geometry: BaseGeometry) -> BaseGeometry:
    return transform(geometry, lambda xy: np.column_stack(projection.transform(xy[:, 0], xy[:, 1])))


def declarations(out: Path, archive: ZipFile) -> None:
    """Polygonise only the two declaration bands. Re-rasterise to check every 20 m centre."""
    categories = {1: "2018_only", 2: "year_only", 3: "both"}
    result = []
    summary = []
    for name in sorted(archive.namelist()):
        if not name.startswith("rasters/"):
            continue
        code, year = Path(name).stem.split("-")
        with MemoryFile(archive.read(name)) as src, src.open() as raster:
            classes = raster.read(13) + 2 * raster.read(14)
            counts = {label: int((classes == i).sum()) for i, label in categories.items()}
            summary.append(
                dict(
                    department=code,
                    year=int(year),
                    **counts,
                    **{k + "_ha": round(n * 0.04, 2) for k, n in counts.items()},
                )
            )
            projection = Transformer.from_crs(raster.crs, 4326, always_xy=True)
            shapes_wgs = []
            for geom, value in shapes(classes, mask=classes > 0, transform=raster.transform):
                region = shape(geom)
                if not region.is_valid:
                    region = region.buffer(0)
                region = orient(region, sign=1.0)
                cells = round(region.area / 400)
                geographic = _project(projection, region)
                if geographic.is_empty or not geographic.is_valid:
                    raise ValueError("Géométrie de recouvrement invalide.")
                result.append(
                    dict(
                        type="Feature",
                        geometry=mapping(geographic),
                        properties=dict(
                            department=code,
                            year=int(year),
                            category=categories[int(value)],
                            cells=cells,
                            area_ha=round(cells * 0.04, 2),
                        ),
                    )
                )
                shapes_wgs.append((geographic, int(value)))
            if shapes_wgs:
                inverse = Transformer.from_crs(4326, raster.crs, always_xy=True)
                check = rasterize(
                    [(_project(inverse, g), v) for g, v in shapes_wgs],
                    out_shape=classes.shape,
                    transform=raster.transform,
                )
                if not np.array_equal(check, classes):
                    raise ValueError("Décalage des cellules à l’export des déclarations.")
    (out / "declarations.geojson").write_bytes(
        _json(dict(type="FeatureCollection", features=result))
    )
    (out / "declarations.csv").write_bytes(csv_table(summary))


def build(out: Path) -> None:
    data = vineyards.report()
    out.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).with_name("vineyards_report.html").read_text(encoding="utf-8")
    overlaps = {
        f"{s['code']}-{r['year']}": base64.b64encode(
            vineyards.overlap(s["code"], r["year"])
        ).decode()
        for s in data["sites"]
        for r in s["seasons"]
        if r["imagery"]
    }
    payload = (
        _json(data | dict(images=pictures(data), overlaps=overlaps))
        .decode()
        .replace("<", r"\u003c")
    )
    (out / "bilan.html").write_text(
        template.replace("__VINEYARDS_DATA__", payload), encoding="utf-8"
    )
    layers(out, data)
    archive = out / "vineyards-wine.zip"
    archive.write_bytes(vineyards.bundle())
    with ZipFile(archive) as z:
        declarations(out, z)
        for name in ("scores.csv", "observations.csv", "predictions.csv"):
            (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase37"))
    build(cli.parse_args().output)
