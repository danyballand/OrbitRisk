"""FAOSTAT units, historical territories, missing values and release integrity."""

import gzip
from collections import Counter

import pytest

from orbitrisk.catalog import global_harvest as source


def test_frozen_panel_has_no_aggregate_or_duplicate():
    data = source.load()
    rows = data["records"]
    keys = {(r["iso"], r["year"], r["crop"]) for r in rows}
    assert len(keys) == len(rows) == 687 * 45
    assert {r["year"] for r in rows} == set(range(1981, 2026))
    assert {r["iso"] for r in rows} == data["names"].keys() == data["meta"]["areas"].keys()
    assert len(data["names"]) == 188
    assert data["names"]["CHN"] == "Chine continentale"
    assert data["meta"]["areas"]["CHN"]["m49"] == "156"
    assert "159" in data["meta"]["excluded_m49"]
    assert not ({"SUN", "CSK", "YUG", "WLD"} & data["names"].keys())
    assert data["meta"]["retrospective"] is True
    assert data["meta"]["unit"] == "t/ha"
    assert data["meta"]["updated"] == "2026-12-31"
    assert data["version"] == source.DIGEST
    assert Counter(r["flag"] for r in rows) == {"A": 21130, "E": 5618, "X": 624, "L": 8, "": 3535}
    present = [r for r in rows if r["value"] is not None]
    assert len({r["iso"] for r in present}) == 186
    assert Counter(r["crop"] for r in present) == {
        "maize": 6844,
        "potato": 6471,
        "rice": 5054,
        "soy": 3872,
        "wheat": 5131,
    }
    assert all((r["value"] is None) == (r["flag"] in ("", "L")) for r in rows)
    # A reported zero is distinct from a missing observation or an absent series.
    assert [(r["iso"], r["year"], r["crop"]) for r in present if r["value"] == 0] == [
        ("SOM", year, "wheat") for year in range(1981, 1985)
    ]


def test_france_tonnes_per_hectare_checked_against_separate_qcl_production_and_area():
    actual = {
        r["crop"]: r["value"]
        for r in source.load()["records"]
        if r["iso"] == "FRA" and r["year"] == 2025
    }
    # Independent QCL elements 5510 (tonnes) and 5312 (ha), rounded to 0.1 kg/ha.
    assert actual == pytest.approx(
        {
            "maize": 13773610 / 1610250,
            "potato": 10171650 / 241430,
            "rice": 99740 / 15590,
            "soy": 397340 / 150140,
            "wheat": 34263790 / 4713630,
        },
        abs=0.00005,
    )
    assert actual["wheat"] == 7.2691


def test_missing_flag_is_not_filled_and_a_unit_change_is_rejected():
    row = {"Item Code": "15", "Item": "Wheat", "Element": "Yield", "Unit": "kg/ha"}
    row.update({f"Y{year}{suffix}": "" for year in source.YEARS for suffix in ("", "N", "F")})
    row.update(Y1981="6000", Y1981F="A", Y1982F="L")
    first, second, *_ = source._extract(row, "FRA")
    assert first["value"] == 6
    assert second["value"] is None
    for changes in (
        {"Y1981F": "L"},
        {"Y1982F": "A"},
        {"Y1981": "-1"},
        {"Unit": "hg/ha"},
        {"Y1982N": "revision"},
    ):
        with pytest.raises(ValueError):
            source._extract(row | changes, "FRA")


def test_archive_and_extract_cannot_be_substituted(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="édition"):
        source.collect(b"new archive", "")
    path = tmp_path / "test.gz"
    path.write_bytes(gzip.compress(b"{}"))
    monkeypatch.setattr(source, "SNAPSHOT", path)
    source.load.cache_clear()
    with pytest.raises(ValueError, match="incompatible"):
        source.load()


def test_m49_codes_are_read_from_the_french_table_only():
    fr = "<td>France</td><td>250</td><td>FR</td><td>FRA</td>"
    table = f'<table id = "downloadTableFR">{fr}</table>'
    assert source._territories(fr + table + fr) == {"250": ("FRA", "France")}
    with pytest.raises(ValueError, match="ambigu"):
        source._territories(table.replace(fr, fr + fr))
