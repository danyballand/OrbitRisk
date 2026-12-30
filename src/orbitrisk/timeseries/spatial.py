"""Compare complete histories on fixed spatial supports."""

from calendar import isleap
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from statistics import correlation, fmean, quantiles
from typing import Any

from shapely import STRtree
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from orbitrisk.timeseries.catalog import observations


@dataclass
class Site:
    code: str
    name: str
    geometry: dict[str, Any]
    values: list[float | None]
    moved: bool = False

    @property
    def complete(self) -> bool:
        return not self.moved and None not in self.values


def histories(rows: list[dict[str, Any]], years: range, raster: bool) -> list[Site]:
    """Build annual values. Duplicate dates or moving sites cannot enter the panel."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[row["code"]].append(row)
    sites = []
    for code, group in groups.items():
        first = group[0]
        field = first["properties"].get("field")
        data = {r["observed_on"]: r["value"] for r in group}
        moved = any(r["geometry"] != first["geometry"] for r in group)
        if len(data) != len(group):
            raise ValueError("Duplicate observation for a site and date")
        annual: list[float | None] = []
        if field in ("RR", "TM"):
            result = observations(
                date(years.start, 1, 1), date(years.stop - 1, 12, 31), data, field
            )
            annual = [p["value"] for p in result[0]["points"]]
        else:
            samples: dict[int, list[float]] = defaultdict(list)
            for day, v in data.items():
                samples[day.year].append(v)
            for year in years:
                expected = 1 if raster else 365 + int(isleap(year))
                annual.append(fmean(samples[year]) if len(samples[year]) == expected else None)
        sites.append(
            Site(code, first["properties"].get("name", code), first["geometry"], annual, moved)
        )
    return sites


def change(series: list[float], split: int) -> dict[str, float]:
    before, after = fmean(series[:split]), fmean(series[split:])
    return {"before": before, "after": after, "delta": after - before}


def aggregate(sites: list[Site], split: int) -> dict[str, Any]:
    panel = [s.values for s in sites if s.complete]
    result: dict[str, Any] = {
        "used": len(panel),
        "total": len(sites),
        "status": "ok" if panel else "incomplete" if sites else "empty",
        "before": None,
        "after": None,
        "delta": None,
        "rank": None,
        "unusual": False,
    }
    if panel:
        annual = [
            fmean(float(v) for v in group if v is not None) for group in zip(*panel, strict=True)
        ]
        result.update(change(annual, split))
        result["annual"] = annual
    return result


def association(sites: list[Site], other: list[Site], split: int) -> dict[str, Any]:
    """Pearson correlation across paired site changes, not across calendar months."""
    lookup = {s.code: s for s in other if s.complete}
    pairs: list[dict[str, Any]] = []
    for s in sites:
        t = lookup.get(s.code)
        if s.complete and t and s.geometry == t.geometry:
            x, y = [change([v for v in p.values if v is not None], split)["delta"] for p in (s, t)]
            pairs.append({"code": s.code, "name": s.name, "x": x, "y": y})
    xs, ys = [p["x"] for p in pairs], [p["y"] for p in pairs]
    valid = len(pairs) >= 3 and len(set(xs)) > 1 and len(set(ys)) > 1
    return {"r": correlation(xs, ys) if valid else None, "pairs": pairs}


def compare(
    sites: list[Site],
    split: int,
    zones: list[dict[str, Any]] | None = None,
    area: BaseGeometry | None = None,
    other: list[Site] | None = None,
) -> dict[str, Any]:
    selected = [s for s in sites if area is None or area.covers(shape(s.geometry).centroid)]
    features: list[dict[str, Any]] = []
    ambiguous = outside = 0
    if zones is None:
        for site in selected:
            properties = aggregate([site], split)
            properties.update(
                code=site.code,
                name=site.name,
                moved=site.moved,
                valid_years=sum(v is not None for v in site.values),
            )
            features.append(dict(type="Feature", geometry=site.geometry, properties=properties))
    else:
        outlines = [shape(z["geometry"]) for z in zones]
        tree = STRtree(outlines)
        members: dict[int, list[Site]] = defaultdict(list)
        for site in selected:
            matches = tree.query(shape(site.geometry).centroid, predicate="covered_by")
            if len(matches) == 1:
                members[int(matches[0])].append(site)
            elif len(matches) > 1:
                ambiguous += 1
            else:
                outside += 1
        for i, zone in enumerate(zones):
            if area is not None and not area.intersects(outlines[i]):
                continue
            props = aggregate(members[i], split)
            props.update(code=zone["code"], name=zone["name"])
            features.append(dict(type="Feature", geometry=zone["geometry"], properties=props))
    ranked = sorted(
        [f["properties"] for f in features if f["properties"]["used"]],
        key=lambda p: (-p["delta"], p["code"]),
    )
    limits = None
    if len(ranked) >= 8:
        q1, _, q3 = quantiles([p["delta"] for p in ranked], n=4, method="inclusive")
        margin = 1.5 * (q3 - q1)
        if margin > 0:
            limits = [q1 - margin, q3 + margin]
    for i, p in enumerate(ranked):
        p["rank"] = ranked[i - 1]["rank"] if i and p["delta"] == ranked[i - 1]["delta"] else i + 1
        p["unusual"] = bool(limits and not limits[0] <= p["delta"] <= limits[1])
    return {
        "type": "FeatureCollection",
        "features": features,
        "summary": aggregate(selected, split),
        "limits": limits,
        "ambiguous": ambiguous,
        "outside": outside,
        "association": association(selected, other, split) if other is not None else None,
    }
