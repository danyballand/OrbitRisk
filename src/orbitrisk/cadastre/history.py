"""Read an object's connected family without crossing uncertain associations."""

from datetime import date
from typing import Any

import psycopg
from psycopg.rows import dict_row

from orbitrisk.cadastre.comparison import Layer
from orbitrisk.cadastre.lineage import EDITIONS, releases
from orbitrisk.cadastre.matching import METHOD


def history(
    db: psycopg.Connection[Any], commune: str, layer: Layer, edition: date, ordinal: int
) -> dict[str, Any]:
    catalog = releases(db, layer)
    item = catalog.get((commune, edition, layer))
    if not item:
        raise LookupError("Unknown edition or commune")
    run = db.execute(
        """SELECT id FROM orbitrisk.lineage_run
        WHERE method=%s AND releases=%s::bigint[]""",
        (METHOD, sorted(i for i, _ in catalog.values())),
    ).fetchone()
    if not run:
        raise ValueError("Build the graph for these releases")
    start = (item[0], ordinal)
    params = (run[0], *start)
    root = db.execute(
        """SELECT previous_event,next_event FROM orbitrisk.lineage_node
         WHERE run_id=%s AND release_id=%s AND ordinal=%s""",
        params,
    ).fetchone()
    if not root:
        raise LookupError("No version with this ordinal")
    pending = {i for i in root if i}
    members = {start}
    linked = {start}
    events: dict[int, dict[str, Any]] = {}
    with db.cursor(row_factory=dict_row) as cur:
        while pending:
            ids = sorted(pending)
            pending.clear()
            cur.execute(
                """SELECT event_id,kind,reason,iou,gain_m2,loss_m2,candidates
                FROM orbitrisk.lineage_event WHERE run_id=%s AND event_id=ANY(%s)""",
                (run[0], ids),
            )
            for row in cur:
                events[row["event_id"]] = row
            cur.execute(
                """SELECT release_id,ordinal,previous_event,next_event
                FROM orbitrisk.lineage_node WHERE run_id=%s AND
                (previous_event=ANY(%s) OR next_event=ANY(%s))""",
                (run[0], ids, ids),
            )
            for row in cur:
                key = (row["release_id"], row["ordinal"])
                members.add(key)
                adjacent = {i for i in (row["previous_event"], row["next_event"]) if i}
                if any(events[i]["kind"] not in {"review", "unknown"} for i in adjacent & set(ids)):
                    linked.add(key)
                    pending.update(adjacent - events.keys())
        pairs = sorted(members)
        cur.execute(
            """SELECT r.id AS release,r.commune,r.edition,r.sha256,r.source_url,
           n.ordinal,n.entity_id,n.previous_event,n.next_event,f.source_id,f.quality,
           ST_Area(f.geom) AS area_m2,ST_AsGeoJSON(ST_Transform(f.geom,4326),15,0)::json AS geometry
           FROM unnest(%s::bigint[],%s::integer[]) AS keys(release_id,ordinal)
           JOIN orbitrisk.lineage_node n USING(release_id,ordinal)
           JOIN orbitrisk.feature_version f USING(release_id,ordinal)
           JOIN orbitrisk.source_release r ON r.id=n.release_id
           WHERE n.run_id=%s ORDER BY r.edition,r.commune,n.ordinal""",
            ([i for i, _ in pairs], [j for _, j in pairs], run[0]),
        )
        features = []
        for row in cur:
            key = (row["release"], row["ordinal"])
            row["linked"] = key in linked
            row["anchor"] = key == start
            row["edition"] = row["edition"].isoformat()
            row["entity_id"] = str(row["entity_id"])
            for side in ("previous_event", "next_event"):
                if row[side] not in events:
                    row[side] = None
            geom = row.pop("geometry")
            features.append({"type": "Feature", "properties": row, "geometry": geom})
    return {
        "type": "FeatureCollection",
        "method": METHOD,
        "layer": layer,
        "editions": [d.isoformat() for d in EDITIONS],
        "features": features,
        "events": [events[i] for i in sorted(events)],
    }
