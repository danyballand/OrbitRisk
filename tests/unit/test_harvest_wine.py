import hashlib
from io import BytesIO
from unittest.mock import Mock

import pytest

from orbitrisk.catalog import harvest_wine as wine


def table(year=2025, columns=21):
    rows = [[""] * columns for _ in range(23)]
    rows[7][0] = f"PRODUCTION {year} DES VINS PAR DÉPARTEMENT"
    rows[10][-1] = "TOTAL"
    rows[18][2], rows[18][-1] = "(ha)", "(hl)"
    rows[21][0], rows[21][2] = "33 GIRONDE", 91264.39569999985
    rows[21][-3:] = [3140782.37, 48710.98, 3189493.349999979]
    rows[22][0] = "TOTAUX"
    return rows


@pytest.mark.parametrize(("year", "columns"), [(2009, 19), (2010, 16), (2012, 22), (2025, 21)])
def test_total_includes_all_production_and_source(year, columns):
    [record] = wine._records(year, table(year, columns))
    assert record["department"] == "33"
    assert record["year"] == year and record["crop"] == "wine"
    assert record["area"] == 91264.3957
    assert record["production"] == 3189493.35
    assert record["status"] == "unknown"
    assert record["url"].startswith(wine.BASE) and " " not in record["url"]
    assert len(record["sha256"]) == 64
    if year == 2025:
        assert record["published"] == "2026-06-22"


def test_departments_missing_cells_zero_and_joint_alsace():
    rows = table(2020)
    for label, area, volume in [
        ("O1 AIN", 3, 0),
        ("2A CORSE-DU-SUD", 42, ""),
        ("2B HAUTE-CORSE", "", ""),
        ("67-68 BAS-RHIN et HAUT-RHIN", 100, 5000),
    ]:
        row = rows[21].copy()
        row[0], row[2], row[-1] = label, area, volume
        rows.insert(-1, row)
    records = wine._records(2020, rows)
    assert [(r["department"], r["production"]) for r in records] == [
        ("33", 3189493.35),
        ("01", 0.0),
        ("2A", None),
    ]


@pytest.mark.parametrize("value", [True, -3, float("nan"), float("inf"), "s"])
def test_invalid_or_secret_measurements_are_never_inferred(value):
    rows = table()
    rows[21][-1] = value
    with pytest.raises(ValueError, match="Montant"):
        wine._records(2025, rows)


def test_checks_layout_and_duplicates():
    rows = table()
    with pytest.raises(ValueError, match="En-tête"):
        wine._records(2024, rows)
    with pytest.raises(ValueError, match="incomplet"):
        wine._records(2025, rows[:-1])
    rows.insert(-1, rows[21])
    with pytest.raises(ValueError, match="répété"):
        wine._records(2025, rows)
    rows[18][-1] = "(l)"
    with pytest.raises(ValueError, match="En-tête"):
        wine._records(2025, rows)


def test_cache_pins_source_revision(monkeypatch, tmp_path):
    raw = b"workbook"
    url = wine.BASE + "sample.xlsx"
    digest = hashlib.sha256(raw).hexdigest()
    request = Mock(side_effect=[BytesIO(raw), BytesIO(b"changed")])
    monkeypatch.setattr(wine, "ROOT", tmp_path)
    monkeypatch.setattr(wine.time, "sleep", lambda _: None)
    monkeypatch.setattr(wine, "urlopen", request)
    assert wine._read(2025, url, digest) == raw
    assert wine._read(2025, url, digest) == raw
    request.assert_called_once()
    path = tmp_path / "2025.xlsx"
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Empreinte"):
        wine._read(2025, url, digest)
    assert path.read_bytes() == b"corrupt"
