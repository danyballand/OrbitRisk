"""Conservative association of candidates on aligned aerial scenes."""

from collections import Counter
from typing import Any

from pyproj import Geod
from shapely import STRtree
from shapely.geometry import box, shape

GEOD = Geod(ellps="WGS84")
MATCH_M = 3
SEARCH_M = 6
Record = dict[str, Any]


def distance(a: Any, b: Any) -> float:
    return float(GEOD.inv(a.x, a.y, b.x, b.y)[2])


def groups(scene: Record, sides: list[list[Record]], threshold: float) -> list[Record]:
    """Keep connected alternatives together, including weak counter-evidence."""
    items = sides[0] + sides[1]
    split = len(sides[0])
    props = [f["properties"] for f in items]
    centers = [shape(f["geometry"]).centroid for f in items]
    links: list[set[int]] = [set() for _ in items]
    index = STRtree(centers[split:])
    for i in range(split):
        # Conservative envelope for metropolitan France, then exact WGS84 distance.
        x, y = centers[i].coords[0]
        for offset in index.query(box(x - 0.0002, y - 0.0002, x + 0.0002, y + 0.0002)):
            j = split + int(offset)
            if (
                props[i]["class"] == props[j]["class"]
                and distance(centers[i], centers[j]) <= SEARCH_M
            ):
                links[i].add(j)
                links[j].add(i)
    boundary = shape(scene["footprint"]).boundary
    seen: set[int] = set()
    result: list[Record] = []
    for seed in range(len(items)):
        if seed in seen or props[seed]["score"] < threshold:
            continue
        component: set[int] = set()
        todo = [seed]
        while todo:
            i = todo.pop()
            if i not in component:
                component.add(i)
                todo.extend(links[i] - component)
        seen.update(component)
        ids = sorted(component)
        before = [items[i] for i in ids if i < split]
        after = [items[i] for i in ids if i >= split]
        reasons = []
        if len(ids) > 2:
            reasons.append("multiple")
        if any(props[i]["score"] < threshold for i in ids):
            reasons.append("weak")
        if any(
            props[i]["edge"]
            or distance(centers[i], boundary.interpolate(boundary.project(centers[i]))) <= SEARCH_M
            for i in ids
        ):
            reasons.append("edge")
        gap = distance(centers[ids[0]], centers[ids[1]]) if len(ids) == 2 else None
        if gap is not None and gap > MATCH_M:
            reasons.append("offset")
        status = "persistent" if before and after else "appeared" if after else "disappeared"
        result.append(
            {
                "type": "Feature",
                "id": f"{scene['block']}-{len(result) + 1}",
                "geometry": items[seed]["geometry"],
                "properties": {
                    "block": scene["block"],
                    "status": "uncertain" if reasons else status,
                    "reasons": reasons,
                    "distance_m": round(gap, 2) if gap is not None else None,
                    "before": before,
                    "after": after,
                },
            }
        )
    return result


def compare(first: Record, last: Record, threshold: float) -> Record:
    runs = [first, last]
    scenes = [{s["block"]: s for s in r["scenes"]} for r in runs]
    years = []
    for blocks in scenes:
        dates = {s["year"] for s in blocks.values()}
        if len(dates) != 1:
            raise ValueError("Expected one edition per run")
        years.append(dates.pop())
    if years[0] >= years[1]:
        raise ValueError("Expected two chronological editions")
    features = []
    included = []
    excluded = []
    fields = ("width", "height", "footprint", "training", "method", "sklearn")
    for block in sorted(scenes[0].keys() | scenes[1].keys()):
        a, b = [s.get(block) for s in scenes]
        if not a or not b or any(k not in a or a[k] != b.get(k) for k in fields):
            excluded.append(block)
            continue
        included.append({"before": a, "after": b})
        sides = [[f for f in r["features"] if f["properties"]["block"] == block] for r in runs]
        features.extend(groups(a, sides, threshold))
    if not included:
        raise ValueError("No compatible scenes")
    return {
        "type": "FeatureCollection",
        "features": features,
        "years": years,
        "scenes": included,
        "excluded": excluded,
        "threshold": threshold,
        "method": "orbitrisk.association.v1",
        "match_m": MATCH_M,
        "search_m": SEARCH_M,
        "counts": Counter(f["properties"]["status"] for f in features),
    }
