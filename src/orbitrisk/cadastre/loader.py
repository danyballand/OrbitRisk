"""Transactional imports. Each archive is a self-contained snapshot."""

import gzip
import json
from pathlib import Path
from typing import Any, Literal

from psycopg import Connection
from psycopg.types.json import Jsonb

from orbitrisk.schemas.releases import ReleaseManifest, VectorRelease


def migrate(conn: Connection[Any], direction: Literal["up", "down"] = "up") -> None:
    script = Path(__file__).with_name(f"001_{direction}.sql")
    with conn.transaction():
        conn.execute(script.read_text(encoding="utf-8"))
        if direction == "up":
            conn.execute(script.with_name("002_up.sql").read_text(encoding="utf-8"))
            conn.execute(script.with_name("003_up.sql").read_text(encoding="utf-8"))


def archive_path(root: Path, release: VectorRelease) -> Path:
    return root / f"{release.commune}-{release.edition}-{release.layer}.gz"


def load_release(
    conn: Connection[Any], manifest: ReleaseManifest, release: VectorRelease, root: Path
) -> tuple[int, bool]:
    """Return release ID and whether this call created the snapshot."""
    if release not in manifest.releases:
        raise ValueError("Release is absent from manifest")
    path = archive_path(root, release)
    release.verify_file(path)
    with conn.transaction():
        key = (manifest.source, release.commune, release.layer, release.edition, release.sha256)
        row = conn.execute(
            """INSERT INTO orbitrisk.source_release
               (source,commune,layer,edition,sha256,license,source_url,feature_count)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT DO NOTHING RETURNING id""",
            (*key, manifest.license, str(release.url), release.feature_count),
        ).fetchone()
        if row is None:
            current = conn.execute(
                """SELECT id,feature_count FROM orbitrisk.source_release
                   WHERE (source,commune,layer,edition,sha256)=(%s,%s,%s,%s,%s)""",
                key,
            ).fetchone()
            if current is None or current[1] != release.feature_count:
                raise ValueError("Conflicting release metadata")
            release_id = int(current[0])
        else:
            release_id = int(row[0])
            _copy_features(conn, release_id, path, release)
        total = conn.execute(
            "SELECT count(*) FROM orbitrisk.feature_version WHERE release_id=%s", (release_id,)
        ).fetchone()
        if total is None or total[0] != release.feature_count:
            raise ValueError("Stored count differs from manifest")
        return release_id, row is not None


def _copy_features(
    conn: Connection[Any], release_id: int, path: Path, release: VectorRelease
) -> None:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        document = json.load(stream)
    if document.get("type") != "FeatureCollection" or "crs" in document:
        raise ValueError("Expected RFC 7946 FeatureCollection without a CRS override")
    features = document["features"]
    if len(features) != release.feature_count:
        raise ValueError("Unexpected feature count")
    conn.execute("CREATE TEMP TABLE incoming (ordinal int, raw jsonb) ON COMMIT DROP")
    with conn.cursor().copy("COPY pg_temp.incoming FROM STDIN") as copy:
        code_field = "id" if release.layer == "communes" else "commune"
        for i, feature in enumerate(features, 1):
            if (
                feature.get("type") != "Feature"
                or feature["properties"][code_field] != release.commune
            ):
                raise ValueError(f"Unexpected feature or commune at row {i}")
            copy.write_row((i, Jsonb(feature)))
    conn.execute(
        """INSERT INTO orbitrisk.feature_version
           (release_id,ordinal,raw_feature,geom,quality,reason)
           SELECT %s,i.ordinal,i.raw,n.geom,n.quality,n.reason
           FROM pg_temp.incoming i
           CROSS JOIN LATERAL orbitrisk.normalize_polygon(i.raw->'geometry') n""",
        (release_id,),
    )
    conn.execute("DROP TABLE pg_temp.incoming")
