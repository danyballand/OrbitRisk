"""Surface moisture is a separate, retrospective measurement with its own support."""

import gzip
import json
from datetime import date

import numpy as np
import pytest

from orbitrisk.catalog import season_soil as soil


def test_published_release_and_actual_coverage():
    study = soil.load()
    esa = study["meta"]["esa_cci"]
    assert study["meta"]["retrospective"] and study["meta"]["available"] is None
    assert esa["published"] == "2026-04-13" and len(esa["requests"]) == 33
    rows = study["records"]
    index = {(r["code"], r["year"], r["month"]): r for r in rows}
    assert len(index) == len(rows) == 96 * 12 * 3
    assert sum(r["moisture"] is not None for r in rows) == 2627
    assert len({r["code"] for r in rows if r["moisture"] is not None}) == 90
    assert all(r["moisture"] is None for r in rows if r["year"] == 2025)
    gironde = index["33", 2024, 5]
    assert gironde["soil_mm"] == pytest.approx(121.836127)
    assert gironde["moisture"] == pytest.approx(0.261476)
    assert gironde["moisture_days"] == 30
    assert gironde["moisture_coverage"] == pytest.approx(67.3348)
    assert index["33", 2025, 5]["soil_mm"] > 0


def test_area_weights_and_equal_days_without_filling_gaps():
    areas = np.array([3.0, 2.0])
    x = np.full((30, 2), np.nan)
    x[:5, :] = [0.1, 0.6]
    x[15:20, 0] = 0.5
    x[20:, 1] = 0.9  # 40% of the department. No qualifying day.
    result = soil._aggregate(x, areas)
    assert result["moisture"] == pytest.approx((0.3 + 0.5) / 2)
    assert result["moisture_days"] == 10
    assert result["moisture_coverage"] == pytest.approx(80)
    x[0] = np.nan
    assert soil._aggregate(x, areas)["moisture"] is None
    x[:5] = np.nan
    x[15:] = 0.5
    assert soil._aggregate(x, areas)["moisture"] is None


def test_invalid_and_duplicate_rows_fail_closed():
    data = json.loads(gzip.decompress(soil.SNAPSHOT.read_bytes()))
    first = data["records"][0]
    for patch in (
        {"moisture_days": 32},
        {"moisture_days": True},
        {"moisture": 1.01},
        {"moisture": float("nan")},
        {"moisture_coverage": -1},
        {"year": 2025},
    ):
        data["records"][0] = first | patch
        with pytest.raises(ValueError):
            soil._index(data)
    data["records"][0] = data["records"][1]
    with pytest.raises(ValueError, match="dupliqué"):
        soil._index(data)
    with pytest.raises(ValueError, match="incomplète"):
        soil._index(data | dict(records=data["records"][1:]))


def test_opendap_coordinates_flags_fill_values_and_truncation(monkeypatch):
    monkeypatch.setattr(soil, "LAT", np.array([45.125]))
    monkeypatch.setattr(soil, "LON", np.array([0.125]))
    dims = "[time = 30][lat = 1][lon = 1]"
    header = f"Float32 sm{dims}\nInt16 flag{dims}\n{soil.DATASET}\nData:\n".encode()

    def vector(items, dtype):
        return np.array([len(items)] * 2, dtype=">u4").tobytes() + np.array(items, dtype).tobytes()

    first = (date(2023, 4, 1) - date(1970, 1, 1)).days
    coords = (
        vector(range(first, first + 30), ">u4") + vector(soil.LAT, ">f4") + vector(soil.LON, ">f4")
    )
    water = vector([0.25, 0, 1.1, -9999, np.nan, 0.2] + [0.5] * 24, ">f4")
    flags = vector([0] * 5 + [1] + [0] * 24, ">i4")
    raw = header + water + coords + flags + coords
    a = soil._read(raw, 2023, 4)
    np.testing.assert_array_equal(a[:2, 0], [0.25, 0])
    assert np.isnan(a[2:6]).all() and np.all(a[6:] == 0.5)
    with pytest.raises(ValueError, match="dates"):
        soil._read(raw, 2024, 4)
    for invalid in [raw[:-1], raw + b"x", raw.replace(b"sm[", b"xx[")]:
        with pytest.raises(ValueError):
            soil._read(invalid, 2023, 4)
