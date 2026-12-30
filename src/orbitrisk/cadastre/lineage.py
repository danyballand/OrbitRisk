"""Transactional, repeatable graph builds for the two-commune pilot."""

from collections import Counter
from datetime import date
from typing import Any

import psycopg
import shapely
from psycopg.types.json import Jsonb
from shapely.geometry.base import BaseGeometry

from orbitrisk.cadastre.comparison import Layer
from orbitrisk.cadastre.matching import METHOD, Node, transitions

EDITIONS = (date(2020, 1, 1), date(2022, 1, 1), date(2024, 1, 1), date(2025, 12, 1))
COMMUNES = ("33281", "33423")


def releases(
    db: psycopg.Connection[Any], layer: Layer
) -> dict[tuple[str, date, str], tuple[int, str]]:
    rows = db.execute(
        """SELECT commune,edition,layer,id,sha256,source FROM orbitrisk.source_release
        WHERE layer IN (%s,'communes') AND edition=ANY(%s) AND commune=ANY(%s)
        ORDER BY edition,commune,layer""",
        (layer, list(EDITIONS), list(COMMUNES)),
    ).fetchall()
    result = {(c, d, kind): (i, h) for c, d, kind, i, h, _ in rows}
    if (
        len(result) != len(COMMUNES) * len(EDITIONS) * 2
        or len(result) != len(rows)
        or len({r[-1] for r in rows}) != 1
    ):
        raise ValueError("Missing or ambiguous pilot releases")
    return result


def snapshot(
    db: psycopg.Connection[Any],
    layer: Layer,
    edition: date,
    catalog: dict[tuple[str, date, str], tuple[int, str]],
) -> tuple[list[Node], BaseGeometry]:
    nodes = []
    masks = []
    for code in sorted({key[0] for key in catalog}):
        mask = catalog[code, edition, "communes"][0]
        release, digest = catalog[code, edition, layer]
        for (wkb,) in db.execute(
            "SELECT ST_AsBinary(geom) FROM orbitrisk.feature_version WHERE release_id=%s", (mask,)
        ):
            masks.append(shapely.from_wkb(wkb))
        for ordinal, source_id, wkb in db.execute(
            """SELECT ordinal,source_id,ST_AsBinary(geom)
               FROM orbitrisk.feature_version WHERE release_id=%s ORDER BY ordinal""",
            (release,),
        ):
            nodes.append(Node.create(release, ordinal, source_id, shapely.from_wkb(wkb), digest))
    return nodes, shapely.union_all(masks)


def build(db: psycopg.Connection[Any], layer: Layer) -> int:
    with db.transaction():
        catalog = releases(db, layer)
        ids = sorted(i for i, _ in catalog.values())
        row = db.execute(
            """INSERT INTO orbitrisk.lineage_run(method,releases)
            VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            (METHOD, ids),
        ).fetchone()
        if not row:
            existing = db.execute(
                """SELECT id FROM orbitrisk.lineage_run
                WHERE method=%s AND releases=%s::bigint[]""",
                (METHOD, ids),
            ).fetchone()
            if not existing:
                raise ValueError("Concurrent build, retry")
            return int(existing[0])
        run = int(row[0])
        invalid = db.execute(
            """SELECT id FROM orbitrisk.release_inventory WHERE id=ANY(%s)
            AND (loaded=0 OR feature_count<>loaded OR quarantined>0)""",
            (ids,),
        ).fetchall()
        if invalid:
            raise ValueError("Incomplete release. Lineage cannot be inferred")
        before, mask = snapshot(db, layer, EDITIONS[0], catalog)
        index = 0
        for edition in EDITIONS[1:]:
            after, other = snapshot(db, layer, edition, catalog)
            counts: Counter[str] = Counter()
            with db.cursor().copy("COPY orbitrisk.lineage_event FROM STDIN") as copy:
                for event in transitions(before, after, mask.intersection(other)):
                    index += 1
                    counts[event.kind] += 1
                    for node in event.parents:
                        node.following = index
                    for node in event.children:
                        node.previous = index
                    copy.write_row(
                        (
                            run,
                            index,
                            event.kind,
                            event.reason,
                            event.iou,
                            event.gain,
                            event.loss,
                            Jsonb(event.candidates),
                        )
                    )
            save_nodes(db, run, before)
            print(layer, edition, counts, flush=True)
            before, mask = after, other
        save_nodes(db, run, before)
        return run


def save_nodes(db: psycopg.Connection[Any], run: int, nodes: list[Node]) -> None:
    with db.cursor().copy("COPY orbitrisk.lineage_node FROM STDIN") as copy:
        for node in nodes:
            copy.write_row(
                (run, node.release, node.ordinal, node.entity, node.previous, node.following)
            )


def main() -> None:
    with psycopg.connect("", autocommit=True) as db:
        for layer in ("batiments", "parcelles"):
            print("Graph", layer, build(db, layer))


if __name__ == "__main__":
    main()
