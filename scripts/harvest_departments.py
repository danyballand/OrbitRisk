"""Rebuild the offline SVG dataset for HarvestMap (Lambert-93).

Source: contours administratifs 2025, data.gouv.fr / IGN, generalised at 1 km.
https://www.data.gouv.fr/datasets/contours-administratifs
The derived harvestDepartments.json is distributed under ODbL 1.0.
https://opendatacommons.org/licenses/odbl/1-0/
"""

import json
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from pyproj import Transformer
from shapely.geometry import Polygon
from shapely.ops import polylabel

BASE = "https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2025/geojson/"
OUTPUT = Path(__file__).resolve().parents[1] / "web/src/harvestDepartments.json"
PROJECT = Transformer.from_crs(4326, 2154, always_xy=True)


def load(layer: str) -> dict[str, Any]:
    with urlopen(f"{BASE}{layer}-1000m.geojson", timeout=30) as response:
        features = json.load(response)["features"]
    return {f["properties"]["code"]: f for f in features}


def project(lon: float, lat: float) -> tuple[int, int]:
    # ViewBox 2360 x 2200. Half-kilometre ticks preserve shared boundaries.
    x, y = PROJECT.transform(lon, lat)
    return round((x - 80000) / 500), round((7130000 - y) / 500)


def paths(feature: dict[str, Any]) -> tuple[str, Polygon]:
    geom = feature["geometry"]
    shapes = geom["coordinates"]
    if geom["type"] == "Polygon":
        shapes = [shapes]
    parts = []
    largest = Polygon()
    for rings in shapes:
        for i, ring in enumerate(rings):
            points = [project(*p) for p in ring[:-1]]
            if len(set(points)) < 3:
                continue
            if not i and (poly := Polygon(points)).area > largest.area:
                largest = poly
            x, y = points[0]
            steps = [
                f"{u - a} {v - b}"
                for (a, b), (u, v) in zip(points, points[1:], strict=False)
                if (a, b) != (u, v)
            ]
            parts.append(f"M{x} {y}l" + " ".join(steps) + "z")
    return "".join(parts), largest


def main() -> None:
    regions = load("regions")
    seen = set()
    rows = []
    for code, feature in sorted(load("departements").items()):
        if len(code) != 2:
            continue
        props = feature["properties"]
        region = props["region"]
        path, poly = paths(feature)
        # A visual label anchor, never used for geographic analysis.
        center = polylabel(poly.buffer(0), tolerance=2)
        item = dict(
            code=code,
            name=props["nom"],
            region=region,
            regionName=regions[region]["properties"]["nom"],
            path=path,
            x=round(center.x),
            y=round(center.y),
            radius=round(center.distance(poly.exterior)),
        )
        if region not in seen:
            item["regionPath"] = paths(regions[region])[0]
            seen.add(region)
        rows.append(item)
    if len(rows) != 96 or len(seen) != 13:
        raise ValueError("Unexpected metropolitan boundaries")
    OUTPUT.write_text(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
