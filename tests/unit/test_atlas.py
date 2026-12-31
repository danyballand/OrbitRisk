import gzip
import hashlib
import json
from email.message import Message
from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError

import numpy as np
import pytest
from pydantic import ValidationError
from pyproj import Geod
from rasterio.errors import RasterioIOError
from shapely.geometry import MultiPolygon, Point, Polygon, box, mapping, shape
from shapely.ops import unary_union

from orbitrisk.catalog import atlas_land, atlas_weather
from orbitrisk.timeseries import atlas

STEP = 1 / 30


def study(zone=None, **changes):
    outline = box(0, 0, 2 * STEP, 2 * STEP) if zone is None else zone
    feature = dict(type="Feature", geometry=mapping(outline), properties={"private": 3})
    params = dict(name="  Parcelles  ", zone=feature, start=2019, end=2020)
    return atlas.Study(**(params | changes))


def weather(west, north, width, height, start, end, progress):
    progress("Météo")
    dims = ((end - start + 1) * 12, height, width)
    return dict(
        source="climate", rain=np.ones(dims), deficit=np.full(dims, 2.0), temp=np.full(dims, 10.0)
    )


def satellite(zone, west, north, step, width, height, years, progress):
    progress("Satellite")
    dims = (len(years), height, width)
    return dict(
        source="land",
        coverage=np.full(dims[1:], 100.0),
        samples=np.full(dims[1:], 529),
        crop=np.full(dims, 50.0),
        built=np.full(dims, 20.0),
        water=np.zeros(dims),
    )


@pytest.fixture(autouse=True)
def providers(monkeypatch, tmp_path):
    monkeypatch.setattr(atlas, "ROOT", tmp_path)
    monkeypatch.setattr(atlas_weather, "grid", Mock(side_effect=weather))
    monkeypatch.setattr(atlas_land, "land", Mock(side_effect=satellite))
    return atlas_weather.grid, atlas_land.land


def test_study_checks_and_precise_extent_limits():
    query = study()
    assert query.name == "Parcelles"
    assert query.zone.properties == {}
    # Multiplication by 30 yields 31.000000000000004 for the eastern edge.
    frame = atlas.extent(box(-119 / 30, 0, 31 / 30, 153 / 30))
    assert (frame.width, frame.height) == (150, 153)
    for settings in (
        dict(name="   "),
        dict(name="a\nb"),
        dict(start="2018"),
        dict(start=1980),
        dict(end=2026),
        dict(end=2019),
        dict(land=1),
        dict(zone=box(-3, 0, 3.1, 1)),
        dict(zone=box(0, 0, 6, 6)),
        dict(zone=box(0, 81, 1, 82)),
        dict(zone=box(0, -57, 1, -56)),
        dict(zone=Polygon([(0, 0, 1), (1, 0, 1), (0, 1, 1)])),
        dict(zone=Polygon([(0, 0), (1, 1), (0, 1), (1, 0)])),
        dict(zone=Point(0, 0).buffer(0.1, quad_segs=2501)),
    ):
        with pytest.raises(ValidationError):
            study(**settings)


def test_clipped_area_holes_islands_and_empty_touches():
    outer = box(0, 0, 3 * STEP, 3 * STEP)
    hole = box(STEP, STEP, 2 * STEP, 2 * STEP)
    island = box(4 * STEP, STEP, 4.5 * STEP, 2 * STEP)
    zone = MultiPolygon([outer.difference(hole), island])
    cells, rows, cols = atlas.partition(zone, atlas.extent(zone))
    pieces = [shape(cell["geometry"]) for cell in cells]
    assert unary_union(pieces).equals(zone)
    assert list(zip(rows, cols, strict=True)) == [
        (0, 0),
        (0, 1),
        (0, 2),
        (1, 0),
        (1, 2),
        (1, 4),
        (2, 0),
        (2, 1),
        (2, 2),
    ]
    assert cells[5]["properties"]["code"] == "4:2"
    assert sum(p.area for p in pieces) == pytest.approx(zone.area)
    # Independent ellipsoidal areas, including the removed centre and partial island.
    geod = Geod(ellps="WGS84")
    areas = [abs(geod.geometry_area_perimeter(g)[0]) / 1e6 for g in (outer, hole, island)]
    measured = sum(c["properties"]["km2"] for c in cells)
    assert measured == pytest.approx(areas[0] - areas[1] + areas[2], rel=1e-6)
    for i, (cell, piece) in enumerate(zip(cells, pieces, strict=True)):
        props = cell["properties"]
        assert props["id"] == i and props["km2"] > 0
        assert piece.contains(Point(props["lon"], props["lat"]))


def test_islands_in_one_cell_ignore_neighbouring_shared_line():
    islands = MultiPolygon(
        [
            box(0.001, 0.001, 0.005, 0.005),
            box(0.011, 0.011, 0.015, 0.015),
            box(STEP, 0.021, 0.056, 0.025),
        ]
    )
    cells, _, _ = atlas.partition(islands, atlas.extent(islands))
    west, east = [shape(c["geometry"]) for c in cells]
    assert west.geom_type == "MultiPolygon" and len(west.geoms) == 2
    assert east.equals(islands.geoms[2])
    assert west.union(east).equals(islands)


def test_cross_equator_seasons_and_leap_weighting(providers):
    weather_mock, satellite_mock = providers
    zone = box(0, -STEP, STEP, STEP)
    query = study(zone, start=2020, end=2021, land=False)

    def series(*args):
        data = weather(*args)
        sequence = np.arange(1, 37)[:, None, None]
        data["rain"][:] = sequence
        data["deficit"][:] = sequence
        data["temp"][:] = 0
        data["temp"][15, 0, 0] = 20  # April 2020, north
        data["temp"][[13, 25], 1, 0] = 30  # February 2020 and 2021, south
        return data

    weather_mock.side_effect = series
    result = atlas.collect(query, Mock())
    assert weather_mock.call_args.args[4:6] == (2019, 2021)
    assert satellite_mock.call_count == 0 and not result["warnings"]
    assert result["years"] == [2020, 2021]
    assert result["weather"] == {"source": "climate"}
    layers = result["layers"]
    assert layers["rain"] == [[222, 222], [366, 366]]
    assert layers["deficit_long"] == [[133, 91], [217, 175]]
    assert layers["deficit_short"] == [[70, 46], [118, 94]]
    assert layers["temp_short"] == [[round(20 * 30 / 122, 3), 0], [0, 0]]
    assert layers["temp_long"] == [
        [round(20 * 30 / 214, 3), round(30 * 29 / 213, 3)],
        [0, round(30 * 28 / 212, 3)],
    ]


def test_missing_values_are_local_and_invalid_shapes_rejected(providers):
    grid, _ = providers
    data = weather(0, 1, 2, 2, 2019, 2020, Mock())
    data["rain"][0, 0, 0] = np.nan
    data["temp"][9, 1, 1] = np.nan
    data["deficit"][4, 1, 0] = np.nan
    grid.side_effect = None
    grid.return_value = data
    layers = atlas.collect(study(land=False), Mock())["layers"]
    assert layers["rain"] == [[None, 12, 12, 12], [12] * 4]
    assert layers["temp_long"][0] == [10, 10, 10, None]
    assert layers["temp_short"][0] == [10] * 4
    assert layers["deficit_short"][0] == [8, 8, None, 8]
    assert layers["deficit_long"][0] == [14, 14, None, 14]
    json.dumps(layers, allow_nan=False)
    grid.return_value = weather(0, 1, 2, 2, 2019, 2020, Mock())
    grid.return_value["temp"][:] = np.nan
    with pytest.raises(ValueError, match="Aucune donnée"):
        atlas.collect(study(), Mock())
    grid.return_value = weather(0, 1, 2, 2, 2020, 2020, Mock())
    with pytest.raises(ValueError, match="Dimensions"):
        atlas.collect(study(), Mock())


def test_satellite_years_and_both_quality_thresholds(providers):
    grid, land = providers

    def partial(*args):
        data = satellite(*args)
        data["coverage"][:] = [[70, 69.99], [100, np.nan]]
        data["samples"][:] = [[10, 50], [9, 0]]
        return data

    land.side_effect = partial
    report = atlas.collect(study(start=2016, end=2024), Mock())
    assert grid.call_args.args[4:6] == (2016, 2024)
    assert land.call_args.args[1:6] == (0, 2 * STEP, STEP, 2, 2)
    assert land.call_args.args[6] == report["landYears"] == list(range(2017, 2024))
    assert report["land"] == dict(source="land")
    assert len(report["layers"]["rain"]) == 9
    assert report["layers"]["crop"] == [[50, None, None, None]] * 7
    assert report["layers"]["water"] == [[0, None, None, None]] * 7
    assert report["cells"][3]["properties"]["coverage"] is None
    assert report["cells"][2]["properties"]["samples"] == 9
    assert report["km2"] == pytest.approx(sum(c["properties"]["km2"] for c in report["cells"]))
    json.dumps(report, allow_nan=False)


def test_optional_land_errors_retain_climate(providers):
    _, land = providers

    def clouds(*args):
        data = satellite(*args)
        data["coverage"][:] = 0
        return data

    for query, failure in (
        (study(start=2010, end=2015), None),
        (study(), clouds),
        (study(), OSError("down")),
    ):
        land.side_effect = failure
        report = atlas.collect(query, Mock())
        assert report["land"] is None and not report["landYears"]
        assert report["warnings"] and "crop" not in report["layers"]
        assert report["layers"]["rain"][0] == [12] * 4
    assert land.call_count == 2


def test_satellite_429_can_be_logged_without_losing_climate(monkeypatch, providers):
    _, land = providers
    monkeypatch.setattr("planetary_computer.sign", lambda url: url)
    monkeypatch.setattr(atlas_land.rasterio, "open", Mock(side_effect=RasterioIOError("HTTP 429")))
    land.side_effect = lambda *_: atlas_land._fetch("30T", 2023)
    report = atlas.collect(study(), Mock())
    assert report["land"] is None and report["warnings"]
    assert report["layers"]["temp_short"] == [[10] * 4] * 2


def test_weather_failure_quota_and_cancellation(providers):
    grid, land = providers
    for error, reason in (
        (HTTPError("https://example.org", 429, "busy", Message(), BytesIO()), "Quota"),
        (OSError("not available"), "indisponible"),
    ):
        grid.side_effect = error
        with pytest.raises(ValueError, match=reason):
            atlas.collect(study(), Mock())
    grid.side_effect = weather
    for interrupt in ("Météo", "Satellite"):

        def cancel(step, message, stop=interrupt):
            if message == stop:
                raise atlas.Cancelled

        with pytest.raises(atlas.Cancelled):
            atlas.collect(study(), cancel)
    assert land.call_count == 1 and atlas.recent() == []


def test_archive_reproducibility_and_integrity():
    report = atlas.collect(study(), Mock())
    key = atlas.store(report)
    assert atlas.store(report) == key
    (summary,) = atlas.recent()
    assert summary["id"] == key and summary["count"] == 4 and summary["land"]
    raw = atlas.load(key)
    assert hashlib.sha256(raw).hexdigest() == key
    assert json.loads(raw) == json.loads(json.dumps(report))
    assert atlas.load("missing") is None
    with atlas.archive() as db:
        db.execute("UPDATE reports SET data = ? WHERE id = ?", (gzip.compress(b"{}"), key))
    with pytest.raises(ValueError, match="incohérente"):
        atlas.load(key)
