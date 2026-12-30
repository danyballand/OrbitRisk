"""Integration tests require a dedicated empty PostGIS database."""

import gzip
import hashlib
import json
import os

import pytest

psycopg = pytest.importorskip("psycopg")

from orbitrisk.cadastre.loader import archive_path, load_release, migrate  # noqa: E402
from orbitrisk.schemas.releases import ReleaseManifest, VectorRelease  # noqa: E402


@pytest.fixture
def database():
    name = os.getenv("ORBITRISK_TEST_DB")
    if not name:
        pytest.skip("Set ORBITRISK_TEST_DB to a dedicated empty PostGIS database")
    with (
        psycopg.connect(dbname=name, autocommit=True) as conn,
        conn.transaction(force_rollback=True),
    ):
        assert conn.execute("SELECT to_regnamespace('orbitrisk')").fetchone() == (None,)
        migrate(conn)
        yield conn


def snapshot(root, geometries, commune="33423"):
    features = [
        {"type": "Feature", "properties": {"commune": commune}, "geometry": geometry}
        for geometry in geometries
    ]
    content = gzip.compress(
        json.dumps({"type": "FeatureCollection", "features": features}).encode()
    )
    release = VectorRelease(
        commune="33423",
        layer="batiments",
        edition="2022-01-01",
        url="https://example.org/archive.gz",
        sha256=hashlib.sha256(content).hexdigest(),
        feature_count=len(features),
    )
    archive_path(root, release).write_bytes(content)
    return ReleaseManifest(source="fixture", license="test", releases=(release,)), release


def polygon(*points):
    return {"type": "Polygon", "coordinates": [[*points, points[0]]]}


TRIANGLE = polygon([1, 45], [1, 46], [2, 45])


def test_repair_quarantine_and_repeat(database, tmp_path):
    bowtie = polygon([1, 45], [2, 46], [1, 46], [2, 45])
    manifest, release = snapshot(
        tmp_path, [TRIANGLE, bowtie, None, polygon([1, 45], [1, 45], [1, 45])]
    )
    key, created = load_release(database, manifest, release, tmp_path)
    assert created
    assert load_release(database, manifest, release, tmp_path) == (key, False)
    assert database.execute(
        "SELECT loaded, valid, repaired, quarantined FROM orbitrisk.release_inventory"
    ).fetchone() == (4, 1, 1, 2)
    raw, srid, valid, reason = database.execute(
        """SELECT raw_feature->'geometry', ST_SRID(geom), ST_IsValid(geom),reason
           FROM orbitrisk.feature_version WHERE ordinal=2"""
    ).fetchone()
    assert raw == bowtie and srid == 2154 and valid and reason
    with pytest.raises(psycopg.errors.RaiseException, match="Refusing"):
        migrate(database, "down")


def test_rollback_then_retry_and_revision(database, tmp_path):
    migrate(database, "down")
    migrate(database)
    bad, release = snapshot(tmp_path, [TRIANGLE], commune="33281")
    with pytest.raises(ValueError, match="commune"):
        load_release(database, bad, release, tmp_path)
    assert database.execute("SELECT count(*) FROM orbitrisk.source_release").fetchone() == (0,)
    for geoms in [[TRIANGLE], [TRIANGLE, None]]:
        manifest, release = snapshot(tmp_path, geoms)
        assert load_release(database, manifest, release, tmp_path)[1]
    assert database.execute("SELECT count(*) FROM orbitrisk.source_release").fetchone() == (2,)
    archive_path(tmp_path, release).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="digest"):
        load_release(database, manifest, release, tmp_path)


def test_coverage_counts_unique_area(database, tmp_path):
    from pathlib import Path

    from orbitrisk.cadastre import loader

    manifest, release = snapshot(tmp_path, [TRIANGLE, TRIANGLE])
    load_release(database, manifest, release, tmp_path)
    query = Path(loader.__file__).with_name("coverage.sql").read_text()
    row = database.execute(query, (json.dumps(TRIANGLE), "33423")).fetchone()
    area = database.execute(
        "SELECT round(ST_Area(geom)::numeric,2) FROM orbitrisk.feature_version LIMIT 1"
    ).fetchone()[0]
    assert row[-3:] == (2, 2, area)
