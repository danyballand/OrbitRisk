"""Generate the portable threshold report with an embedded metropolitan decision map."""

import argparse
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import numpy as np
from pyproj import Transformer
from shapely import affinity, get_parts, total_bounds, transform
from shapely.geometry import shape

from orbitrisk.catalog import coverage, fields, wine_models
from orbitrisk.timeseries.forecast import _json


def paths() -> dict[str, str]:
    """Project the 2019 department layer to a square Lambert-93 view with a common scale."""
    with ZipFile(coverage.SNAPSHOT) as z:
        name = "boundaries.geojson"
        raw = fields._verified(z, name, coverage.report()["files"][name])
    project = Transformer.from_crs(4326, 2154, always_xy=True).transform
    polygons = {
        f["id"]: transform(
            shape(f["geometry"]), lambda xy: np.column_stack(project(xy[:, 0], xy[:, 1]))
        )
        for f in json.loads(raw)["features"]
    }
    west, south, east, north = total_bounds(list(polygons.values()))
    scale = 624 / max(east - west, north - south)
    matrix = [
        scale,
        0,
        0,
        -scale,
        320 - scale * (west + east) / 2,
        320 + scale * (south + north) / 2,
    ]
    result = {}
    for code, geom in polygons.items():
        parts = get_parts(affinity.affine_transform(geom, matrix))
        result[code] = "".join(
            "M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in list(ring.coords)[:-1]) + "Z"
            for p in parts
            for ring in [p.exterior, *p.interiors]
        )
    return result


def build(out: Path) -> None:
    data: dict[str, Any] = wine_models.report()
    out.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).with_name("wine_models_report.html").read_text(encoding="utf-8")
    payload = _json(data | dict(paths=paths())).decode().replace("<", r"\u003c")
    (out / "bilan.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
    archive = out / "wine-models.zip"
    archive.write_bytes(wine_models.bundle())
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.endswith((".csv", ".geojson")) and name != "boundaries.geojson":
                (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase39"))
    build(cli.parse_args().output)
