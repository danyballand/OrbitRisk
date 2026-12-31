"""Catalog compatibility with existing imports and point observations."""

import json
import os
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth, catalog
from orbitrisk.api.main import app

psycopg = pytest.importorskip("psycopg")
from orbitrisk.cadastre.loader import migrate  # noqa: E402
from orbitrisk.catalog.ingest import ingest, initialize  # noqa: E402


@pytest.fixture
def db(monkeypatch):
    # Isolate requests by test while enforcing the normal limit within each scenario.
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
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


def test_raster_series(db, tmp_path, monkeypatch):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    files = ["2021-01-01.tif", "2022-01-01.tif", "2023-01-01.tif"]
    for name, pixels in zip(files, [[0, 10], [-9999, -9999], [4, 12]], strict=True):
        with rasterio.open(
            tmp_path / name,
            "w",
            driver="GTiff",
            width=2,
            height=1,
            transform=from_origin(1, 45, 1, 1),
            crs="EPSG:4326",
            dtype="float32",
            count=1,
            nodata=-9999,
        ) as image:
            image.write(np.asarray([pixels], dtype="float32"), 1)
    spec = tmp_path / "frames.json"
    spec.write_text(
        json.dumps(
            dict(
                topic="test",
                kind="raster",
                title="Test",
                unit="mm",
                territory="test",
                license="test",
                source="fixture",
                source_url="https://example.org",
                start_date="2021-01-01",
                end_date="2023-12-31",
                files=files,
            )
        )
    )
    key = ingest(db, spec)
    assert ingest(db, spec) == key
    db.row_factory = psycopg.rows.dict_row
    monkeypatch.setattr(catalog, "connection", lambda: nullcontext(db))
    client = TestClient(app, headers={"X-API-Key": "dev-orbitrisk-key"})
    url = "/v2/catalog/" + key
    c = client.get(url + "/coverage").json()
    assert c["minimum"] == 0 and c["maximum"] == 12 and len(c["dates"]) == 3
    assert client.get(url + "/raster/2022-01-01").content == (tmp_path / files[1]).read_bytes()
    assert client.get(url + "/raster/2025-01-01").status_code == 404
    response = client.post(url + "/series").json()
    assert [p["value"] for p in response["series"][0]["points"]] == [5, None, 8]
    area = {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[1, 44], [2, 44], [2, 45], [1, 45], [1, 44]]],
        },
    }
    response = client.post(url + "/series", json=area).json()
    assert [p["value"] for p in response["series"][0]["points"]] == [0, None, 4]
    assert client.post(url + "/series?site=invalid").status_code == 404
    assert client.post(url + "/series?start=2026-01-01").status_code == 422
    with rasterio.open(tmp_path / files[1], "r+") as image:
        image.transform = from_origin(2, 45, 1, 1)
    with pytest.raises(ValueError, match="grid changed"):
        ingest(db, spec)


def test_spatial_api(db, monkeypatch):
    from datetime import date

    from orbitrisk.catalog import sync
    from orbitrisk.catalog.ingest import Manifest

    meta = dict(
        territory="33",
        start_date="2020-01-01",
        end_date="2021-12-31",
        license="test",
        source_url="https://example.org",
        source="fixture",
        files=["fixture"],
    )
    source = Manifest(**meta, kind="measurement", title="Rain", topic="precipitation", unit="mm")
    areas = Manifest(**meta, kind="vector", title="Boundaries", topic="contours_communaux")
    rows = [
        (
            date(y, m, 1),
            float(y - 2020),
            dict(station="33001", name="A", field="RR"),
            dict(type="Point", coordinates=[1, 44]),
        )
        for y in (2020, 2021)
        for m in range(1, 13)
    ]
    polygon = dict(type="Polygon", coordinates=[[[0, 43], [2, 43], [2, 45], [0, 45], [0, 43]]])
    key, boundaries = sync.publish(
        db, [(source, rows), (areas, [(None, None, dict(code="33001", nom="A"), polygon)])]
    )
    db.row_factory = psycopg.rows.dict_row
    monkeypatch.setattr(catalog, "connection", lambda: nullcontext(db))
    client = TestClient(app)
    path = f"/v2/catalog/{key}/spatial?start=2020&split=2020&end=2021"
    assert client.post(path).status_code == 401
    client.headers["X-API-Key"] = "dev-orbitrisk-key"
    r = client.post(
        path + "&boundaries=" + boundaries, json={"type": "Feature", "geometry": polygon}
    )
    assert r.status_code == 200
    assert r.json()["features"][0]["properties"]["delta"] == 12
    assert client.post(path + "&secondary=" + key).status_code == 422
    assert client.post(path.replace("split=2020", "split=2021")).status_code == 422
    assert client.post(path + "&boundaries=" + key).status_code == 422
    assert client.post(path.replace(key, "dataset-9999")).status_code == 404


def test_detection_publication_and_review_api(db, monkeypatch):
    pytest.importorskip("sklearn")
    from orbitrisk.detection.pipeline import Scene, publish

    meta = dict(
        block="sample",
        year=2024,
        width=100,
        height=100,
        training="test",
        method="tree",
        sklearn="1",
        footprint={"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]},
    )
    geom = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
    preview = b"test image"
    scene = Scene(
        meta,
        preview,
        [(None, None, {"score": 0.85, "block": "sample", "class": "pool", "edge": False}, geom)],
    )
    key = publish(db, 2024, [scene])
    assert publish(db, 2024, [scene]) == key
    empty = publish(db, 2021, [Scene({**meta, "year": 2021}, preview, [])])
    db.row_factory = psycopg.rows.dict_row
    monkeypatch.setattr(catalog, "connection", lambda: nullcontext(db))
    client = TestClient(app)
    url = f"/v2/catalog/{key}/scenes"
    assert client.get(url).status_code == 401
    path = f"/v2/catalog/{empty}/tracks/{key}"
    assert client.get(path).status_code == 401
    assert client.get(url + "/sample").status_code == 401
    client.headers["X-API-Key"] = "dev-orbitrisk-key"
    assert client.get(url).json()["features"][0]["properties"]["score"] == 0.85
    assert client.get(url + "/sample").content == preview
    assert client.get(url + "/absent").status_code == 404
    assert client.get(url.replace(key, empty)).json()["features"] == []
    assert len(client.get("/v2/catalog?topic=pool_candidates").json()["datasets"]) == 2

    assert client.get(path).json()["counts"] == {"appeared": 1}
    assert client.get(path + "?threshold=0.9").json()["features"] == []
    assert client.get(path + "?threshold=2").status_code == 422
    assert client.get(path.replace(empty, key)).status_code == 422
    assert client.get(path.replace(empty, "dataset-9999")).status_code == 404


def test_survey_api(db, monkeypatch):
    pytest.importorskip("sklearn")
    from shapely.geometry import box, mapping

    from orbitrisk.api import surveys
    from orbitrisk.catalog.ingest import Manifest, save
    from orbitrisk.detection.grid import plan
    from orbitrisk.detection.survey import boundary, publish, summarize

    manifest = Manifest(
        topic="contours_communaux",
        kind="vector",
        title="Test",
        territory="33",
        start_date="2020-01-01",
        end_date="2020-12-31",
        license="test",
        source="fixture",
        source_url="https://example.org",
        files=["fixture"],
    )
    save(
        db,
        manifest,
        [(None, None, dict(code="33001", nom="A"), mapping(box(-0.61, 44.82, -0.609, 44.821)))],
        "a" * 64,
    )
    bid, _, name, area = boundary(db, "33001")
    cores = plan(area)
    data = summarize(
        area, cores, {y: {c.key: {"features": []} for c in cores} for y in (2021, 2024)}, 0.75
    )
    data.update(name=name, code="33001")
    key = publish(db, bid, data)
    assert publish(db, bid, data) == key
    db.row_factory = psycopg.rows.dict_row
    monkeypatch.setattr(surveys, "connection", lambda: nullcontext(db))
    client = TestClient(app)
    url = "/v2/catalog/surveys"
    assert client.get(url).status_code == 401
    assert client.post(url + "/job/33001").status_code == 401
    client.headers["X-API-Key"] = "dev-orbitrisk-key"
    assert client.get(url).json()["results"][0]["id"] == key
    assert client.get(f"{url}/{key}").json()["result"]["common"] == len(cores)
    assert client.get(url + "/plan/33001").json()["blocks"] == 2 * len(cores)
    assert client.get(url + "/plan/99999").status_code == 404
    assert client.post(url + "/job/33001").status_code == 403
    monkeypatch.setattr(surveys, "local", lambda request: True)
    monkeypatch.setattr(surveys, "job", {})
    monkeypatch.setattr(
        surveys, "Thread", lambda **kwargs: type("NoWorker", (), {"start": lambda self: None})()
    )
    assert client.post(url + "/job/33001").status_code == 202
    assert client.post(url + "/job/33001").status_code == 409
    assert client.delete(url + "/job/33002").status_code == 409
    assert client.delete(url + "/job/33001").json()["stopping"]


def test_phenomenon_options_and_gaps(db, monkeypatch):
    from orbitrisk.api import phenomena

    db.row_factory = psycopg.rows.dict_row
    monkeypatch.setattr(phenomena, "connection", lambda: nullcontext(db))
    client = TestClient(app)
    url = "/v2/phenomena"
    compare = url + "/territories"
    assert client.get(compare).status_code == 401
    assert client.get(url + "/climate?code=33281").status_code == 401
    query = dict(topic="trees", code="33281", start=2017, end=2023)
    assert client.get(url).status_code == 401
    assert client.post(url, json=query).status_code == 401
    client.headers["X-API-Key"] = "dev-orbitrisk-key"
    assert client.get(url).json()["towns"] == []
    for suffix in ("?x=pool", "?start=2016", "?x=trees&y=trees", "?x=unknown", "?start=2023"):
        assert client.get(compare + suffix).status_code == 422
    assert client.get(url + "/climate?code=33281").status_code == 404
    assert client.get(url + "/climate?code=bad").status_code == 422
    assert client.post(url, json=query).status_code == 404
    assert client.post(url, json={**query, "start": 2023}).status_code == 422
    assert client.post(url, json={**query, "topic": "unknown"}).status_code == 422


def test_playback_snapshot_and_grid_fingerprints(db, monkeypatch, tmp_path):
    from shapely.geometry import box, mapping

    from orbitrisk.api import phenomena
    from orbitrisk.catalog.ingest import Manifest, save
    from orbitrisk.timeseries import climate

    manifest = Manifest(
        topic="contours_communaux",
        kind="vector",
        title="Test",
        territory="33",
        start_date="2020-01-01",
        end_date="2020-12-31",
        license="test",
        source="fixture",
        source_url="https://example.org",
        files=["fixture"],
    )
    save(
        db,
        manifest,
        [(None, None, dict(code="33001", nom="A"), mapping(box(-0.61, 44.82, -0.6, 44.83)))],
        "a" * 64,
    )
    db.row_factory = psycopg.rows.dict_row
    monkeypatch.setattr(phenomena, "connection", lambda: nullcontext(db))
    monkeypatch.setattr(climate, "ROOT", tmp_path)
    totals, grid = tmp_path / "totals", tmp_path / "grid"
    monkeypatch.setattr(phenomena, "CACHE", totals)
    monkeypatch.setattr(phenomena.transitions, "CACHE", grid)
    client = TestClient(app)
    url = "/v2/phenomena/timeline"
    assert client.get(url).status_code == 401
    client.headers["X-API-Key"] = "dev-orbitrisk-key"
    assert client.get(url).json()["years"] == {}
    totals.write_text(json.dumps(dict(boundary="wrong")))
    assert client.get(url).status_code == 409
    stamp = dict(boundary="a" * 64, assets={"2017": "digest"})
    annual = {str(y): dict(built=1, water=0, trees=2, vegetation=3) for y in range(2017, 2024)}
    totals.write_text(json.dumps(dict(**stamp, rows={"33001": dict(pixels=4, annual=annual)})))
    grid.write_text(json.dumps(dict(**stamp, changes={"built": {}})))
    result = client.get(url).json()
    assert result["rows"][0]["values"]["built"]["2023"] == 25
    assert result["rows"][0]["path"].startswith("M")
    assert result["grid"]["changes"] == {"built": {}}
    grid.write_text(json.dumps(dict(boundary="a" * 64, assets={})))
    assert client.get(url).json()["grid"] is None
