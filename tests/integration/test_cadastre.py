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


def add_map(db, year, layer, boxes):
    release_id = db.execute(
        """INSERT INTO orbitrisk.source_release
           (source,license,commune,layer,edition,source_url,sha256,feature_count)
           VALUES ('test','fixture','33423',%s,%s,'https://example.org','fixture',%s)
           RETURNING id""",
        (layer, f"{year}-01-01", len(boxes)),
    ).fetchone()[0]
    for i, (x0, y0, x1, y1) in enumerate(boxes, 1):
        db.execute(
            """INSERT INTO orbitrisk.feature_version(release_id,ordinal,raw_feature,quality,geom)
            VALUES (%s,%s,'{}','valid',ST_Multi(ST_MakeEnvelope(%s,%s,%s,%s,2154)))""",
            (release_id, i, 400000 + x0, 6400000 + y0, 400000 + x1, 6400000 + y1),
        )


def comparison_request(**extra):
    from orbitrisk.cadastre.comparison import ComparisonRequest

    return ComparisonRequest(commune="33423", before="2020-01-01", after="2022-01-01", **extra)


def test_partial_coverage_overlap_and_filtered_geometry(database):
    from orbitrisk.cadastre.comparison import compare

    add_map(database, 2020, "communes", [(0, 0, 20, 10)])
    add_map(database, 2022, "communes", [(0, 0, 15, 10)])
    add_map(database, 2020, "batiments", [(0, 0, 10, 10), (0, 0, 10, 10), (17, 0, 20, 10)])
    add_map(database, 2022, "batiments", [(5, 0, 15, 10)])
    result = compare(database, comparison_request())
    meta = result["metadata"]
    assert meta["before_m2"] == meta["after_m2"] == 100
    assert meta["gain_m2"] == meta["loss_m2"] == meta["excluded_m2"] == 50
    assert meta["net_m2"] == 0 and meta["compared_m2"] == 150
    assert len(result["features"]) == 3
    filtered = compare(database, comparison_request(min_area_m2=51))
    assert filtered["metadata"]["gain_m2"] == 50
    assert filtered["metadata"]["hidden_parts"] == 2
    assert [f["properties"]["kind"] for f in filtered["features"]] == ["excluded"]


def test_known_empty_vs_missing_and_disjoint(database):
    from orbitrisk.cadastre.comparison import CoverageError, compare

    for year in (2020, 2022):
        add_map(database, year, "batiments", [(30, 0, 40, 10)])
    with pytest.raises(CoverageError, match="Missing"):
        compare(database, comparison_request())
    for year in (2020, 2022):
        add_map(database, year, "communes", [(0, 0, 20, 10)])
    result = compare(database, comparison_request())
    assert result["features"] == [] and result["metadata"]["before_m2"] == 0
    with pytest.raises(CoverageError, match="No common"):
        compare(database, comparison_request(area={"type": "Feature", "geometry": TRIANGLE}))


def test_boundary_jitter_and_revisions(database):
    from orbitrisk.cadastre.comparison import CoverageError, compare

    for year in (2020, 2022):
        add_map(database, year, "communes", [(0, 0, 20, 10)])
    add_map(database, 2020, "batiments", [(0, 0, 10, 10)])
    add_map(database, 2022, "batiments", [(0.01, 0, 10.01, 10)])
    result = compare(database, comparison_request(min_area_m2=1))
    assert result["metadata"]["gain_m2"] == pytest.approx(0.1)
    assert result["metadata"]["loss_m2"] == pytest.approx(0.1)
    assert result["features"] == []
    database.execute(
        "UPDATE orbitrisk.source_release SET sha256='alternate' WHERE layer='batiments'"
    )
    add_map(database, 2022, "batiments", [(0, 0, 10, 10)])
    with pytest.raises(CoverageError, match="Multiple"):
        compare(database, comparison_request())


def test_full_area_cache_isolated_from_custom_areas(database, tmp_path):
    from orbitrisk.cadastre.comparison import CoverageError, compare

    for year in (2020, 2022):
        add_map(database, year, "communes", [(0, 0, 20, 10)])
        add_map(database, year, "batiments", [(0, 0, 10, 10)])
    first = compare(database, comparison_request(), cache_dir=tmp_path)
    assert compare(database, comparison_request(), cache_dir=tmp_path) == first
    with pytest.raises(CoverageError):
        compare(
            database,
            comparison_request(area={"type": "Feature", "geometry": TRIANGLE}),
            cache_dir=tmp_path,
        )
    database.execute("UPDATE orbitrisk.source_release SET sha256='newrevision'")
    compare(database, comparison_request(), cache_dir=tmp_path)
    assert len(list(tmp_path.glob("*.json"))) == 2


def test_family_history(database, monkeypatch):
    from orbitrisk.cadastre import lineage
    from orbitrisk.cadastre.history import history

    monkeypatch.setattr(lineage, "COMMUNES", ("33423",))
    with pytest.raises(ValueError, match="Missing"):
        lineage.build(database, "batiments")
    for d in lineage.EDITIONS:
        add_map(database, d.year, "communes", [(0, 0, 100, 100)])
        shapes = (
            [(0, 0, 20, 10), (30, 0, 40, 10)]
            if d.year == 2020
            else [(0, 0, 10, 10), (10, 0, 20, 10), (35, 0, 45, 10)]
        )
        add_map(database, d.year, "batiments", shapes)
    database.execute(
        "UPDATE orbitrisk.source_release SET edition='2025-12-01' WHERE edition='2025-01-01'"
    )
    database.execute("UPDATE orbitrisk.source_release SET sha256=md5(id::text)")
    run = lineage.build(database, "batiments")
    assert lineage.build(database, "batiments") == run
    family = history(database, "33423", "batiments", lineage.EDITIONS[-1], 1)
    assert len(family["features"]) == 7
    assert len({f["properties"]["entity_id"] for f in family["features"]}) == 3
    assert family["events"][0]["kind"] == "split"
    uncertain = history(database, "33423", "batiments", lineage.EDITIONS[0], 2)
    assert [e["kind"] for e in uncertain["events"]] == ["review"]
    assert [f["properties"]["linked"] for f in uncertain["features"]] == [True, False]
    with pytest.raises(LookupError):
        history(database, "33423", "batiments", lineage.EDITIONS[0], 999)
