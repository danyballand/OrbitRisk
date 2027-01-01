"""Cross-check global supports, seasonal filters and retrospective yield evaluation."""

import csv
import io
from zipfile import ZipFile

import numpy as np
import pytest
from rasterio.io import MemoryFile

from orbitrisk.catalog import earth_grid, harvest, land, land_build
from orbitrisk.timeseries import land as engine
from orbitrisk.timeseries.climate_shift import PROFILES, YEARS, score


@pytest.fixture(scope="module")
def data():
    return land.load()


def test_origins_and_shared_support(data):
    mask = engine.common(data)
    assert len(mask) == 31615 and mask.sum() == 29616
    assert np.isnan(data["gap_long"]).all(axis=0).sum() == 317
    assert np.isnan(data["awc"][mask]).any()
    assert np.all((data["crop"][:, mask] >= 0) & (data["crop"][:, mask] <= 100))
    assert np.all((data["slope"][mask] >= 0) & (data["slope"][mask] < 90))
    assert np.all(data["gap_short"][:, mask] <= data["gap_long"][:, mask])
    assert np.all(data["gap_short"][:, mask] >= 0)
    spatial = earth_grid.load()
    assert data["meta"]["climate"] == spatial["meta"]["sha256"]
    assert np.isclose(data["area"].sum(), spatial["area"].sum())
    for i in [3688, 4049, 10684]:
        ix = data["ids"] == i
        for key in ("long", "short", "rain"):
            expected = spatial[key].reshape(44, -1)[:, i]
            np.testing.assert_allclose(
                np.average(data[key][:, ix], weights=data["area"][ix], axis=1),
                expected,
                rtol=0,
                atol=0.006,
            )


def test_no_interpolation_or_constant_zero_for_unknown_sites():
    a = np.array([[np.nan, np.nan, 2.0, 4.0], [np.nan, np.nan, 1.0, 1.0]])
    out = land_build.reduce_pixels(a, 50, 2)
    assert np.isnan(out[0, 0])
    assert 1.99 < out[0, 1] < 2
    assert np.array_equal(land_build.reduce_pixels(np.zeros((2, 2)), 0, 2), [[0]])


def test_ten_season_filters_are_inclusive_and_co_located():
    scores = np.full((44, 4), 70.0)
    gaps = np.full_like(scores, 200.0)
    gaps[0, 0] = 201.0
    scores[-1, 1] = 69.0
    screens = engine.screens(
        scores, gaps, np.array([1, 1, 1, 0], bool), np.array([1, 1, 0, 0], bool)
    )
    assert screens.shape == (4, 7, 4)
    assert screens[0, 4].tolist() == [False, True, False, False]
    assert screens[-1, 4].tolist() == [True, False, False, False]
    assert not screens[:, 3].any()
    assert (screens[:, 2] <= screens[:, 1]).all()
    assert (screens[:, 1] <= screens[:, 0]).all()
    assert (screens[:, 3:] <= screens[:, 2:3]).all()
    assert (screens[:, 3:-1] <= screens[:, 4:]).all()


@pytest.mark.parametrize("profile", PROFILES)
def test_independent_scores_and_area_shares(data, profile):
    rule = PROFILES[profile]
    scores, gaps, soil, site = engine.signals(data, profile)
    ids = np.flatnonzero(engine.common(data) & (data["ids"] == 3688))
    assert len(ids) > 1
    for i in ids:
        expected = [
            score(t, p, rule, 70)
            for t, p in zip(data[rule["season"]][:, i], data["rain"][:, i], strict=True)
        ]
        np.testing.assert_allclose(scores[:, i], expected)
    result = land.report()
    n = next(n for n, c in enumerate(result["cells"]) if c["id"] == 3688)
    selected = (
        site[ids] & (scores[-10:, ids].mean(axis=0) >= 70) & (gaps[-10:, ids].mean(axis=0) <= 300)
    )
    assert result["results"][profile]["shares"][n][-1][5] == pytest.approx(
        100 * np.average(selected, weights=data["area"][ids]), abs=0.0051
    )
    assert (site <= soil).all()


def test_fold_is_independent_of_current_and_later_targets():
    def trial(change):
        sample = [
            dict(
                year=year,
                baseline=5.0,
                deviation=(n - 5 if year < 2020 else change),
                x=[n * 2, n % 2, 1, 2],
            )
            for year in range(2015, 2023)
            for n in range(10)
        ]
        return engine.replay(sample)

    a, b = trial(0), trial(100)
    for left, right in zip(a, b, strict=True):
        if left["year"] == 2020:
            assert left["train"] == 50
            for k in ("climate", "water", "terrain"):
                assert left[k] == right[k]
    assert a[-1]["terrain"] != b[-1]["terrain"]


@pytest.mark.parametrize("profile", PROFILES)
def test_yield_replay_is_paired_by_year_and_department(profile):
    result = land.report()["results"][profile]
    replay = result["backtest"]
    obs = {
        (r.department, r.year): r.yield_ha
        for r in harvest.load()[0].records
        if r.crop == result["crop"]
    }
    rows = replay["rows"]
    assert {r["year"] for r in rows} == set(range(2020, 2026))
    assert len({(r["code"], r["year"]) for r in rows}) == len(rows) == replay["summary"]["n"]
    for row in rows:
        code, y = row["code"], row["year"]
        assert engine.MIN_COVERAGE <= row["coverage"] <= 100
        assert row["actual"] == obs[code, y]
        assert row["baseline"] == pytest.approx(np.mean([obs[code, y - i] for i in range(1, 6)]))
    for k in ("baseline", "climate", "water", "terrain"):
        assert replay["summary"][k] == pytest.approx(
            np.mean([abs(r[k] - r["actual"]) for r in rows])
        )


def test_zip_rasters_and_tables(data):
    report = land.report()
    assert report["years"] == list(YEARS)
    assert report["summary"]["cells"] == 2424
    with ZipFile(io.BytesIO(land.bundle())) as z:
        with MemoryFile(z.read("support.tif")) as mem, mem.open() as raster:
            assert raster.shape == (360, 720)
            assert raster.crs.to_epsg() == 4326
            assert np.array_equal(raster.read(1)[earth_grid.load()["mask"]], engine.common(data))
        with MemoryFile(z.read("potato.tif")) as mem, mem.open() as raster:
            ids = [c["id"] for c in report["cells"]]
            assert raster.xy(0, 0) == (-179, 89)
            assert raster.descriptions[-1] == "2025_400mm"
            np.testing.assert_allclose(
                raster.read(raster.count).ravel()[ids],
                [c[-1][-1] for c in report["results"]["potato"]["shares"]],
            )
        assert z.read("water.csv").count(b"\n") == 44 * len(ids) + 1
        assert z.read("potential.csv").count(b"\n") == 4 * 4 * len(ids) + 1
        records = list(csv.DictReader(io.StringIO(z.read("backtests.csv").decode("utf-8-sig"))))
        assert len(records) == sum(
            r["backtest"]["summary"]["n"] for r in report["results"].values()
        )
