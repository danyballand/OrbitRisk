"""Audit seasonal scores, persistent changes and surface-weighted connected zones."""

import numpy as np
import pytest

from orbitrisk.catalog import earth_grid
from orbitrisk.timeseries import climate_shift, earth_shift


def _grid(rows=1, cols=1):
    return dict(
        years=list(range(1982, 2026)),
        lat=np.linspace(60, -60, rows),
        lon=(np.arange(cols) + 0.5) * 360 / cols - 180,
        area=np.ones((rows, cols)),
        long=np.full((44, rows, cols), 14.0),
        short=np.full((44, rows, cols), 17.0),
        rain=np.full((44, rows, cols), 750.0),
    )


@pytest.mark.parametrize("name", ["pinot", "wine", "potato", "carrot"])
def test_profile_and_rolling_windows_replay_point_method(name):
    grid = _grid()
    grid["long"][:, 0, 0] = np.linspace(10, 22, 44)
    grid["short"][:, 0, 0] = np.linspace(27, 16, 44)
    grid["rain"][:, 0, 0] = np.linspace(300, 1270, 44)
    p = climate_shift.PROFILES[name]
    d = earth_shift.analyze(grid, name)
    checks = []
    for weight in (50, 70, 90):
        annual = np.array(
            [
                climate_shift.score(t, r, p, weight)
                for t, r in zip(grid[p["season"]][:, 0, 0], grid["rain"][:, 0, 0], strict=True)
            ]
        )
        delta = annual[-10:].mean() - annual[:10].mean()
        checks.extend([delta, annual[-20:-10].mean() - annual[:10].mean()])
        key = "change" if weight == 70 else f"change{weight}"
        assert d[key].item() == pytest.approx(delta)
        if weight == 70:
            np.testing.assert_allclose(d["annual"][:, 0, 0], annual)
            np.testing.assert_allclose(
                d["windows"][:, 0, 0], [annual[i : i + 10].mean() for i in range(35)]
            )
            assert d["previous"].item() == pytest.approx(annual[-20:-10].mean())
            assert d["slope"].item() == pytest.approx(np.polyfit(grid["years"], annual, 1)[0] * 10)
    assert d["low"].item() == pytest.approx(min(checks))
    assert d["high"].item() == pytest.approx(max(checks))


def test_scores_precede_temporal_aggregation():
    grid = _grid()
    grid["long"][::2] = 10
    grid["long"][1::2] = 20
    # Mean temperature is 15, but no season is in the target range.
    result = earth_shift.analyze(grid, "pinot")
    np.testing.assert_array_equal(result["windows"], 30)
    assert result["slope"].item() == 0


def test_persistence_requires_both_decades_all_weights_and_includes_exact_threshold():
    grid = _grid(cols=8)
    grid["long"][:10] = [12, 16, 12, 12, 13.6, 14, 13.6001, 12]
    grid["long"][-20:-10] = [14, 18, 12, 14, 14, 13.6, 14, 14]
    grid["long"][-10:] = [14, 18, 14, 14, 14, 13.6, 14, 12]
    grid["rain"][-20:, 0, 3] = 350
    d = earth_shift.analyze(grid, "pinot")
    assert d["status"].tolist() == [[1, -1, 0, 0, 1, -1, 0, 0]]
    assert d["change"][0, 3] > 5
    assert d["change50"][0, 3] < 0
    assert d["low"][0, 4] == pytest.approx(5)
    assert d["high"][0, 5] == pytest.approx(-5)
    assert d["summary"]["gain"]["count"] == d["summary"]["loss"]["count"] == 2


def test_only_shared_edges_connect_and_only_a_global_grid_wraps():
    grid = _grid(3, 5)
    # First row joins across ±180°. Last row has the same sign but cannot wrap north.
    grid["long"][:10] = [
        [12, 14, 14, 14, 12],
        [14, 12, 14, 14, 14],
        [12, 14, 14, 14, 14],
    ]
    grid["long"][-20:, 0, 1] = 18
    zones = earth_shift.analyze(grid, "pinot")["zones"]
    assert [(z["direction"], z["cells"]) for z in zones] == [
        (1, [0, 4]),
        (-1, [1]),
        (1, [6]),
        (1, [10]),
    ]
    assert [z["id"] for z in zones] == [1, 2, 3, 4]
    grid["lon"] = np.arange(5)
    regional = earth_shift.analyze(grid, "pinot")["zones"]
    assert all(len(zone["cells"]) == 1 for zone in regional)
    assert len(regional) == 5


def test_area_weights_exclude_water_partial_coverage_and_any_missing_season():
    grid = _grid(cols=5)
    grid["land"] = np.array([[2, 10, 8, 2, 0]])
    grid["area"][:] = [1, 3, 7, 0, 0]
    grid["long"][:10, 0, :3] = [10, 12, 10]
    grid["rain"][13, 0, 2] = np.nan  # Outside all three comparison periods.
    result = earth_shift.analyze(grid, "pinot")
    for key in ["slope", "status", "change", "low", "high", "windows", "annual"]:
        assert np.isnan(result[key][..., 2:]).all()
    summary = result["summary"]
    assert summary["land"] == {"count": 4, "area": 22.0}
    assert summary["valid"] == summary["gain"] == {"count": 2, "area": 4.0}
    assert summary["missing"] == {"count": 2, "area": 18.0}
    [zone] = result["zones"]
    assert zone["cells"] == [0, 1]
    assert zone["center"] == 1
    assert zone["area"] == 4.0
    assert zone["baseline"] == summary["baseline"] == 56.25
    assert zone["recent"] == summary["recent"] == 100
    assert zone["change"] == summary["change"] == 43.75
    assert summary["slope"] == pytest.approx(np.average(result["slope"][0, :2], weights=[1, 3]))


def test_wholly_missing_never_means_zero_and_source_arrays_are_unchanged():
    grid = _grid()
    grid["short"][0] = np.nan
    d = earth_shift.analyze(grid, "carrot")
    assert np.isnan(d["annual"]).all()
    assert d["summary"]["change"] is None
    assert d["summary"]["missing"] == {"count": 1, "area": 1}
    assert d["zones"] == []
    assert grid["short"][-1].item() == 17
    assert earth_shift.analyze(grid, "pinot")["summary"]["baseline"] == 100


@pytest.mark.parametrize(
    "change",
    [
        dict(years=[1982] * 44),
        dict(years=list(range(29))),
        dict(years=list(range(44))[:-1] + [44]),
        dict(lat=[90]),
        dict(lon=[180]),
        dict(land=[[0.5]]),
        dict(area=[[np.nan]]),
        dict(area=[[-1]]),
        dict(area=[[1, 2]]),
        dict(long=np.full((44, 1, 1), np.inf)),
        dict(rain=np.full((44, 1, 1), -0.1)),
        dict(rain=np.zeros((43, 1, 1))),
    ],
)
def test_inconsistent_grids_and_impossible_values_fail(change):
    with pytest.raises(ValueError):
        earth_shift.analyze(_grid() | change, "pinot")


def test_unknown_profile_rejected():
    with pytest.raises(ValueError):
        earth_shift.analyze(_grid(), "other")


@pytest.mark.parametrize(
    "profile,cell,change,status,gains,losses",
    [
        ("pinot", 4049, -28.28, -1, 282, 226),
        ("wine", 4049, -2.20, 0, 281, 162),
        ("potato", 3688, 15.88, 0, 274, 182),
        ("carrot", 3688, 22.35, 1, 274, 212),
    ],
)
def test_archived_grid_reproduces_examples_and_partitions_all_signed_area(
    profile, cell, change, status, gains, losses
):
    grid = earth_grid.load()
    result = earth_shift.analyze(grid, profile)
    assert result["status"].flat[cell] == status
    assert result["change"].flat[cell] == pytest.approx(change, abs=0.005)
    summary = result["summary"]
    assert summary["valid"]["count"] == 2598
    assert summary["gain"]["count"] == gains
    assert summary["loss"]["count"] == losses
    assert sum(summary[k]["area"] for k in ("gain", "loss", "other")) == pytest.approx(
        summary["valid"]["area"]
    )
    for sign, key in [(1, "gain"), (-1, "loss")]:
        zones = [z for z in result["zones"] if z["direction"] == sign]
        assert all(z["center"] in z["cells"] for z in zones)
        assert sum(z["area"] for z in zones) == pytest.approx(summary[key]["area"])
        expected = np.flatnonzero(result["status"] == sign)
        assert sorted(i for z in zones for i in z["cells"]) == expected.tolist()
