import numpy as np
import pytest

from orbitrisk.catalog.territories import totals
from orbitrisk.timeseries.territories import change, statistics


def test_land_cover_denominator_and_exclusions():
    data = totals(
        dict(
            common=np.array([True, False, True, True, True]),
            inside=np.ones(5, dtype=bool),
            years=["2017", "2023"],
            layers=[np.array([2, 7, 5, 1, 7]), np.array([7, 2, 5, 1, 7])],
        )
    )
    assert data["excluded"] == 1
    assert change(data, "built", 2017, 2023, True) == 25
    assert change(data, "vegetation", 2017, 2023, False) == -0.01
    assert change(data, "water", 2017, 2023, False) == 0


def test_weather_uses_one_point_per_cell_and_drops_unpaired_rows():
    rows = [dict(code=str(i), cell=str(i // 2), x=i, y=-(i // 2)) for i in range(10)]
    rows.append(dict(code="outside", cell=None, x=75, y=None))
    stats = statistics(rows, True, False)
    assert len(stats["points"]) == 5
    assert stats["points"][0]["x"] == 0.5
    assert stats["r"] == pytest.approx(-1)
    assert rows[-1]["outlier"]
    assert statistics(rows, True, True)["r"] is None
    assert statistics(rows[:8], True, False)["r"] is None


def test_constant_series_and_null_not_zero():
    rows = [dict(code=str(i), x=0, y=i) for i in range(12)]
    rows.append(dict(code="missing", x=None, y=4))
    stats = statistics(rows, False, False)
    assert stats["fences"] is None
    assert stats["r"] is None
    assert len(stats["points"]) == 12
