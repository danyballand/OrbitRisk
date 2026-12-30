"""Offline fixtures for public connectors."""

import gzip
import json
from datetime import date

import pytest

pytest.importorskip("psycopg")
from orbitrisk.catalog import sync  # noqa: E402

URL = sync.BASE + "MENSQ_33_previous-1950-2024.csv.gz"
INDEX = {"resources": [{"url": URL}]}


def test_archives_complete_and_unambiguous():
    assert sync.archives(INDEX, "33", 2016, 2024) == [URL]
    with pytest.raises(ValueError, match="Missing"):
        sync.archives(INDEX, "33", 2016, 2025)
    with pytest.raises(ValueError, match="Ambiguous"):
        sync.archives({"resources": INDEX["resources"] * 2}, "33", 2016, 2024)


def test_station_months_are_independent(monkeypatch):
    header = "NUM_POSTE;NOM_USUEL;LAT;LON;AAAAMM;RR;QRR;NBRR;TM;QTM;NBTM\n"
    sample = (
        "33000001;Alpha;44;-1;202002;0;1;29;13;1;28\n"
        "33000001;Alpha;44;-1;202003;4;9;31;-2;1;31\n"
        "33000001;Alpha;44;-1;202004;3;1;28;;0;0\n"
    )
    raw = {sync.INDEX: json.dumps(INDEX).encode(), URL: gzip.compress((header + sample).encode())}
    monkeypatch.setattr(sync, "download", raw.__getitem__)
    (rain, rr), (temp, tm) = sync.climate("33", 2020, 2020)
    assert (rain.unit, temp.unit) == ("mm", "°C")
    assert len(rr) == len(tm) == 1
    assert rr[0][:2] == (date(2020, 2, 1), 0)
    assert tm[0][:2] == (date(2020, 3, 1), -2)
    assert rr[0][2]["station"] == "33000001"
    assert rr[0][3]["coordinates"] == [-1, 44]
    raw[URL] = gzip.compress((header + sample + sample).encode())
    with pytest.raises(ValueError, match="duplicate"):
        sync.climate("33", 2020, 2020)


def test_town_snapshot(monkeypatch):
    point = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [-1, 44]},
        "properties": {"nom": "Test", "code": "33281"},
    }
    monkeypatch.setattr(sync, "download", lambda url: json.dumps(point).encode())
    spec, rows = sync.towns("33")
    assert spec.kind == "vector" and len(rows) == 1
    with pytest.raises(ValueError, match="municipal"):
        sync.towns("75")


def test_municipal_boundaries(monkeypatch):
    feature = {
        "type": "Feature",
        "properties": {"nom": "A", "code": "33281"},
        "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
    }

    def fetch(url):
        assert "geometry=contour" in url
        return json.dumps(feature).encode()

    monkeypatch.setattr(sync, "download", fetch)
    spec, rows = sync.towns("33", boundaries=True)
    assert spec.topic == "contours_communaux" and len(rows) == 1
    feature["geometry"] = {"type": "Point", "coordinates": [0, 0]}
    with pytest.raises(ValueError, match="municipal"):
        sync.towns("33", boundaries=True)
