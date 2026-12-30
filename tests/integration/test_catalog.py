"""Catalog compatibility with existing imports and point observations."""

import json
import os
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import catalog
from orbitrisk.api.main import app

psycopg = pytest.importorskip("psycopg")
from orbitrisk.cadastre.loader import migrate  # noqa: E402
from orbitrisk.catalog.ingest import ingest, initialize  # noqa: E402


@pytest.fixture
def db():
    name = os.getenv("ORBITRISK_TEST_DB")
    if not name:
        pytest.skip("Set ORBITRISK_TEST_DB to a dedicated empty PostGIS database")
    with (
        psycopg.connect(dbname=name, autocommit=True) as conn,
        conn.transaction(force_rollback=True),
    ):
        assert conn.execute("SELECT to_regnamespace('orbitrisk')").fetchone() == (None,)
        migrate(conn)
        initialize(conn)
        yield conn


def test_catalog(db, tmp_path, monkeypatch):
    initialize(db)
    path = Path("examples/catalog_vignes.json")
    key = ingest(db, path)
    assert ingest(db, path) == key
    with pytest.raises(psycopg.Error, match="Refusing"), db.transaction():
        migrate(db, "down")
    csv = tmp_path / "rain.csv"
    csv.write_text("date,longitude,latitude,value\n2020-03-01,1,44,0\n2022-03-01,2,45,7.4\n")
    spec = tmp_path / "rain.json"
    spec.write_text(
        json.dumps(
            dict(
                topic="rain",
                title="Synthetic",
                source="Test",
                source_url="https://example.org",
                license="test",
                territory="test",
                kind="measurement",
                start_date="2020-01-01",
                end_date="2022-12-31",
                unit="mm",
                files=["rain.csv"],
            )
        )
    )
    rain = ingest(db, spec)
    db.execute("""INSERT INTO orbitrisk.source_release
        (source,license,commune,layer,edition,source_url,sha256,feature_count)
        VALUES ('test','fixture','33423','batiments','2020-01-01','https://example.org','x',1)""")
    db.execute("""INSERT INTO orbitrisk.feature_version(release_id,ordinal,raw_feature,quality,geom)
        VALUES (1,1,'{}','valid',ST_Multi(ST_MakeEnvelope(400000,6400000,400010,6400010,2154)))""")
    db.row_factory = psycopg.rows.dict_row
    monkeypatch.setattr(catalog, "connection", lambda: nullcontext(db))
    client = TestClient(app, headers={"X-API-Key": "dev-orbitrisk-key"})
    url = "/v2/catalog"
    assert len(client.get(url).json()["datasets"]) == 3
    assert client.get(url + "?topic=rain&start=2023-01-01").json()["datasets"] == []
    assert client.get(url + "?kind=measurement").json()["datasets"][0]["unit"] == "mm"
    assert client.get(url + "/cadastre-1/features").json()["features"][0]["geometry"]
    assert client.get(url + "/dataset-999/features").status_code == 404
    assert client.get(f"{url}/{key}/features?limit=2").json()["next_after"] == 2
    assert client.get(f"{url}/{key}/features?after=2").json()["features"][0]["id"] == 3
    coverage = client.get(f"{url}/{rain}/coverage").json()
    assert coverage == {"bbox": [1, 44, 2, 45], "dates": ["2020-03-01", "2022-03-01"]}
    assert client.get(url + "/cadastre-1/coverage").json()["dates"] == []
    assert client.get(url + "/dataset-999/coverage").status_code == 404
    endpoint = f"{url}/{rain}/features"
    assert client.get(endpoint + "?start=2021-01-01&end=2021-12-31").json()["features"] == []
    values = client.get(endpoint + "?bbox=0,43,1.1,45").json()["features"]
    assert len(values) == 1 and values[0]["properties"]["value"] == 0
    assert (
        client.get(endpoint + "?start=2022-03-01").json()["features"][0]["properties"]["value"]
        == 7.4
    )


def test_atomic_import(db, tmp_path):
    path = tmp_path / "test.json"
    spec = json.loads(Path("examples/catalog_vignes.json").read_text())
    spec["files"] = ["objects.geojson"]
    path.write_text(json.dumps(spec))
    features = [
        dict(type="Feature", properties={}, geometry=dict(type="Point", coordinates=[x, 45]))
        for x in [1, 200]
    ]
    (tmp_path / "objects.geojson").write_text(
        json.dumps(dict(type="FeatureCollection", features=features))
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        ingest(db, path)
    assert db.execute("SELECT count(*) FROM orbitrisk.dataset").fetchone() == (0,)
    migrate(db, "down")


def test_atomic_sync(db, monkeypatch):
    from orbitrisk.catalog import sync

    point = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [-1, 44]},
        "properties": {"nom": "Test", "code": "33281"},
    }
    monkeypatch.setattr(sync, "download", lambda url: json.dumps(point).encode())
    batch = sync.towns("33")
    with pytest.raises(ValueError, match="Empty"):
        sync.publish(db, [batch, (batch[0], [])])
    assert db.execute("SELECT count(*) FROM orbitrisk.dataset").fetchone() == (0,)
    keys = sync.publish(db, [batch])
    assert sync.publish(db, [batch]) == keys
