"""Station matching on synthetic polygons and the existing pilot coordinates, offline."""

import hashlib
import json
from io import BytesIO

import pytest
from shapely.geometry import MultiPolygon, Point, Polygon, box, mapping

from orbitrisk.catalog import coverage_sites as geo
from orbitrisk.catalog import dated_weather, spring


def feature(code, geometry):
    return dict(
        properties=dict(code=code, nom="Département " + code, region=geo.REGIONS[code]),
        geometry=mapping(geometry),
    )


def test_all_pilot_stations_keep_the_same_anchor_and_distance():
    pilot = spring.report("wine")["sites"]
    assert {s["code"] for s in pilot} == set(geo.SITES)
    for s in pilot:
        shape = Point(s["lon"], s["lat"]).buffer(0.01)
        row = geo._site(feature(s["code"], shape))
        assert row["pilot"] and row["anchor"] == s["name"]
        assert row["lon"] == s["lon"] and row["lat"] == s["lat"]
        for season in s["seasons"]:
            for key in ("station", "station_name", "distance_km"):
                assert row[key] == season[key]


def test_department_centroid_ignores_outlying_island_and_uses_geodesic_distance():
    name, x, y = dated_weather.STATIONS["07790"]
    main = box(x - 0.2, y - 0.2, x + 0.2, y + 0.2)
    minor = box(8.7, 41.8, 8.8, 41.9)
    row = geo._site(feature("2B", MultiPolygon([minor, main])))
    assert not row["pilot"] and row["region"] == "94"
    assert row["code"] == "2B" and row["station"] == "07790" and row["station_name"] == name
    assert row["station_lon"] == x and row["station_lat"] == y
    assert main.contains(Point(row["lon"], row["lat"]))
    assert 0 < row["distance_km"] < 0.1


def test_an_outside_centroid_is_replaced_by_an_inside_point():
    outer = box(2, 48, 3, 49)
    hole = box(2.4, 48.4, 2.6, 48.6)
    shape = Polygon(outer.exterior, [hole.exterior])
    row = geo._site(feature("92", shape))
    assert "intérieur" in row["anchor"]
    assert shape.contains(Point(row["lon"], row["lat"]))


def test_unexpected_region_or_misplaced_pilot_is_rejected():
    record = feature("33", box(2.1, 49.2, 2.2, 49.3))
    with pytest.raises(ValueError, match="hors du département"):
        geo._site(record)
    record["properties"]["region"] = "94"
    with pytest.raises(ValueError, match="région"):
        geo._site(record)


def test_metropolitan_codes_are_distinct_complete_and_unique(monkeypatch):
    features = []
    for code in geo.harvest.DEPARTMENTS:
        _, x, y = geo.SITES.get(code, ("", 3, 47))
        features.append(feature(code, box(x - 0.01, y - 0.01, x + 0.01, y + 0.01)))
    features.append(dict(properties=dict(code="972")))
    monkeypatch.setattr(geo, "_read", lambda: json.dumps(dict(features=features)).encode())
    rows = geo.sites()
    assert len(rows) == 96 and {s["code"] for s in rows} >= {"01", "2A", "2B"}
    assert sum(s["pilot"] for s in rows) == 30
    features.append(features[0])
    with pytest.raises(ValueError, match="dupliqué"):
        geo.sites()
    del features[:2]
    with pytest.raises(ValueError, match="incomplète"):
        geo.sites()


def test_download_pins_both_header_and_bytes_with_offline_default(monkeypatch, tmp_path):
    path = tmp_path / "cache" / "departements.geojson"
    monkeypatch.setattr(geo, "PATH", path)
    raw = b"{}"
    reply = BytesIO(raw)
    reply.headers = {"Last-Modified": "Mon, 04 May 2026 10:07:39 GMT"}
    monkeypatch.setattr(geo, "urlopen", lambda *args, **kwargs: reply)
    with pytest.raises(FileNotFoundError):
        geo._read()
    with pytest.raises(ValueError, match="Empreinte"):
        geo._read(fetch=True)
    assert not path.exists()
    monkeypatch.setitem(geo.SOURCE, "sha256", hashlib.sha256(raw).hexdigest())
    reply = BytesIO(raw)
    reply.headers = {}
    with pytest.raises(ValueError, match="non datée"):
        geo._read(fetch=True)
    assert not path.exists()
    reply = BytesIO(raw)
    reply.headers = {"Last-Modified": "Mon, 04 May 2026 10:07:39 GMT"}
    assert geo._read(fetch=True) == geo._read() == raw
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="Empreinte"):
        geo._read()
