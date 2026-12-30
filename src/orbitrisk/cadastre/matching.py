"""Conservative correspondence between adjacent dated sets of Lambert-93 footprints."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

import shapely as geo
from shapely.geometry.base import BaseGeometry

METHOD = "orbitrisk.cadastral_lineage.v1"


@dataclass
class Node:
    release: int
    ordinal: int
    source_id: str | None
    shape: BaseGeometry
    entity: UUID
    previous: int | None = None
    following: int | None = None

    @classmethod
    def create(
        cls, release: int, ordinal: int, source_id: str | None, shape: BaseGeometry, digest: str
    ) -> "Node":
        return cls(
            release,
            ordinal,
            source_id,
            shape,
            uuid5(NAMESPACE_URL, f"orbitrisk:{digest}:{ordinal}"),
        )


@dataclass
class Event:
    parents: list[Node]
    children: list[Node]
    kind: str
    reason: str
    candidates: list[dict[str, Any]]
    iou: float | None = None
    gain: float | None = None
    loss: float | None = None


def classify(parents: list[Node], children: list[Node], links: list[dict[str, Any]]) -> Event:
    left = geo.union_all([n.shape for n in parents]) if len(parents) > 1 else parents[0].shape
    right = geo.union_all([n.shape for n in children]) if len(children) > 1 else children[0].shape
    if left.equals(right):
        gain = loss = 0.0
    else:
        gain = right.difference(left).area
        loss = left.difference(right).area
    iou = (left.area - loss) / (left.area + gain)
    event = Event(parents, children, "review", "complex_overlap", links, iou, gain, loss)
    if len(parents) == len(children) == 1:
        link = links[0]
        if iou >= 0.80 or (
            iou >= 0.55 and max(link["before_fraction"], link["after_fraction"]) >= 0.96
        ):
            event.reason = "strong_overlap"
        elif link["same_source_id"] and iou >= 0.45:
            event.reason = "parcel_id_and_overlap"
        else:
            event.reason = "weak_overlap"
            return event
        if gain + loss <= 0.01:
            event.kind = "stable"
        elif loss <= 0.05 * gain:
            event.kind = "expanded"
        elif gain <= 0.05 * loss:
            event.kind = "reduced"
        else:
            event.kind = "reshaped"
    elif min(len(parents), len(children)) == 1:
        split = len(parents) == 1
        fraction = "after_fraction" if split else "before_fraction"
        pieces = children if split else parents
        combined = right if split else left
        overlapping = sum(p.shape.area for p in pieces) > combined.area * 1.01
        if not overlapping and iou >= 0.88 and all(x[fraction] >= 0.85 for x in links):
            event.kind = "split" if split else "merged"
            event.reason = "partition_overlap"
        else:
            event.reason = "uncertain_partition"
    return event


def transitions(before: list[Node], after: list[Node], coverage: BaseGeometry) -> Iterator[Event]:
    """Visit each connected bipartite component once. Never force a best match."""
    geo.prepare(coverage)
    tree = geo.STRtree([n.shape for n in after])
    forward: dict[int, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    reverse: dict[int, list[int]] = defaultdict(list)
    for i, a in enumerate(before):
        for j in sorted(tree.query(a.shape, predicate="dwithin", distance=1.5)):
            b = after[j]
            same = bool(a.source_id and a.source_id == b.source_id)
            if a.shape == b.shape:
                fa = fb = 1.0
                distance = 0.0
            else:
                overlap = a.shape.intersection(b.shape).area
                fa, fb = overlap / a.shape.area, overlap / b.shape.area
                distance = a.shape.centroid.distance(b.shape.centroid)
                if max(fa, fb) < 0.10 and not same and distance > 1.5:
                    continue
            link = {
                "before": [a.release, a.ordinal],
                "after": [b.release, b.ordinal],
                "before_fraction": fa,
                "after_fraction": fb,
                "distance_m": distance,
                "same_source_id": same,
            }
            forward[i].append((j, link))
            reverse[j].append(i)

    seen = set()
    for i, a in enumerate(before):
        if i in seen:
            continue
        if not forward[i]:
            yield unmatched(a, coverage, True)
            continue
        parents = []
        children = set()
        links = []
        todo = [i]
        while todo:
            k = todo.pop()
            if k in seen:
                continue
            seen.add(k)
            parents.append(before[k])
            for j, link in forward[k]:
                links.append(link)
                if j not in children:
                    children.add(j)
                    todo.extend(reverse[j])
        successors = [after[j] for j in sorted(children)]
        event = classify(parents, successors, links)
        if not all(coverage.covers(n.shape) for n in parents + successors):
            event.kind, event.reason = "unknown", "outside_common_coverage"
        if event.kind in {"stable", "expanded", "reduced", "reshaped"}:
            successors[0].entity = parents[0].entity
        yield event
    for j, b in enumerate(after):
        if not reverse[j]:
            yield unmatched(b, coverage, False)


def unmatched(node: Node, coverage: BaseGeometry, earlier: bool) -> Event:
    event = Event(
        [node] if earlier else [],
        [] if earlier else [node],
        "absent_after" if earlier else "absent_before",
        "no_candidate",
        [],
    )
    if not coverage.covers(node.shape):
        event.kind, event.reason = "unknown", "outside_common_coverage"
    return event
