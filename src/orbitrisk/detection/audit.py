"""Cross-check pilot track locations against the independent visual clicks."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from pyproj import Transformer
from shapely.geometry import Point, shape

from orbitrisk.api.catalog import tracks
from orbitrisk.detection.tracking import MATCH_M, distance


def audit(result: dict[str, Any], labels: dict[str, Any]) -> Counter[tuple[str, bool, bool]]:
    project = Transformer.from_crs(4326, 3857, always_xy=True)
    inverse = Transformer.from_crs(3857, 4326, always_xy=True)
    points = {}
    for pair in result["scenes"]:
        for scene in pair.values():
            block = scene["block"]
            year = str(scene["year"])
            if scene["rgb_sha256"] != labels["rgb_sha256"][f"{year}/{block}"]:
                raise ValueError("Reference imagery differs")
            west, south, east, north = shape(scene["footprint"]).bounds
            left, top = project.transform(west, north)
            right, bottom = project.transform(east, south)
            points[block, year] = [
                Point(
                    *inverse.transform(
                        left + x * (right - left) / 1024, top + y * (bottom - top) / 1024
                    )
                )
                for x, y in labels["evaluation"][year][block]
            ]
    counts: Counter[tuple[str, bool, bool]] = Counter()
    for feature in result["features"]:
        props = feature["properties"]
        anchor = shape(feature["geometry"]).centroid
        before, after = [
            any(distance(anchor, point) <= MATCH_M for point in points[props["block"], str(year)])
            for year in result["years"]
        ]
        counts[props["status"], before, after] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("earlier")
    parser.add_argument("later")
    args = parser.parse_args()
    labels = json.loads(Path("examples/pool_centers.json").read_bytes())
    summary = audit(tracks(args.earlier, args.later, 0.75), labels)
    print("status,reference_before,reference_after,cases")
    for (status, before, after), count in sorted(summary.items()):
        print(f"{status},{before},{after},{count}")
