"""Reconcile the cross-scale comparisons and the exported GIS files against local source grids."""

import csv
import io
import json
from zipfile import ZipFile

import numpy as np
import pytest
from rasterio.io import MemoryFile

from orbitrisk.catalog import climate_shift, earth, earth_grid, earth_reference
from orbitrisk.timeseries.climate_shift import PROFILES, score


def test_cells_and_windows_share_the_same_fixed_support():
    data = earth.report()
    grid = earth_grid.load()
    ids = [row["id"] for row in data["cells"]]
    assert ids == np.flatnonzero(grid["area"] > 0).tolist()
    assert sorted(ids + data["excluded"]) == np.flatnonzero(grid["land"] > 0).tolist()
    for profile, result in data["results"].items():
        assert [row["id"] for row in result["cells"]] == ids
        params = PROFILES[profile]
        for cell in (3688, 4049, 10684):
            idx = ids.index(cell)
            row = result["cells"][idx]
            lat, lon = divmod(cell, 180)
            t = grid[params["season"]][:, lat, lon].astype(float)
            r = grid["rain"][:, lat, lon].astype(float)
            values = [score(a, b, params, 70) for a, b in zip(t, r, strict=True)]
            for series, raw, tol in [
                ("temp", t, 0.00051),
                ("rain", r, 0.00051),
                ("windows", values, 0.000051),
            ]:
                expected = [np.mean(raw[i : i + 10]) for i in range(35)]
                np.testing.assert_allclose(row[series], expected, atol=tol, rtol=0)


def test_comparison_does_not_assign_a_neighbour_to_an_excluded_point():
    sites = climate_shift.report()["sites"]
    cells = {c["id"] for c in earth.report()["cells"]}
    rows = earth.report()["checks"]["points"]
    assert len(rows) == len(sites) == 28
    assert {r["id"] for r in rows if r["cell"] is None} == {
        p["id"] for p in sites if p["name"] in ("Kōfu", "Yinchuan", "Paarl", "Otago central")
    }
    for site, row in zip(sites, rows, strict=True):
        assert site["id"] == row["id"]
        if row["cell"] is None:
            assert row["scores"] is None
            continue
        assert row["cell"] in cells
        for key, values in row["scores"].items():
            assert values["detail"] == site["profiles"][key]["change"]["score"]


def test_regional_comparison_weights_the_common_surface_only():
    # Nominal 1/30° Atlas cells on opposite sides of Greenwich. One excluded
    # subpixel, and one missing observation *between* the two decades.
    mask = np.ones((360, 720), dtype=bool)
    mask[90, 361] = False
    t = np.full((44, 4), 15.0)
    t[-10:, 1] = 18
    t[12, 3] = np.nan
    local = dict(
        name="Test",
        version="a",
        codes=["-1:1350", "0:1350", "15:1350", "1:1350"],
        km2=[1.0, 3.0, 5.0, 8.0],
        temp_long=t,
        temp_short=t,
        rain=np.full_like(t, 720),
    )
    values = np.full((90, 180), -99.0)
    values[22, 89:91] = [4.0, 8.0]
    changes = dict.fromkeys(PROFILES, values)
    result = earth_reference._regional({"mask": mask}, local, changes)
    assert result["total"] == 4 and result["n"] == 2
    assert result["common"] == 4 and result["cell"] == 22 * 180 + 90
    assert result["coverage"] == pytest.approx(400 / 17)
    assert result["scores"]["pinot"] == {"grid": 7.0, "detail": -26.25}
    mask.fill(False)
    row = earth_reference._regional({"mask": mask}, local, changes)
    assert row["scores"] is None and row["cell"] is None and row["common"] == 0


def test_disagreement_between_products_is_preserved_in_the_report():
    regions = earth.report()["checks"]["regions"]
    assert [r["n"] for r in regions] == [3256, 1168, 1009, 930]
    assert [r["total"] for r in regions] == [3276, 1176, 1009, 930]
    pinot = regions[0]["scores"]["pinot"]
    assert pinot["grid"] < 0 < pinot["detail"]
    assert [round(pinot[k], 2) for k in ("grid", "detail")] == [-8.14, 1.35]


def test_geospatial_exports_align_with_the_dashboard():
    data = earth.report()
    with ZipFile(io.BytesIO(earth.bundle())) as z:
        with MemoryFile(z.read("mask.tif")) as mem, mem.open() as raster:
            assert raster.shape == (360, 720)
            np.testing.assert_array_equal(raster.read(1), earth_grid.load()["mask"])
        for key, result in data["results"].items():
            with MemoryFile(z.read(key + ".tif")) as mem, mem.open() as raster:
                assert raster.crs.to_epsg() == 4326
                assert raster.xy(0, 0) == (-179, 89)
                assert raster.shape == (90, 180)
                assert raster.nodata == -9999
                status = raster.read(raster.descriptions.index("status") + 1)
                assert np.all(status.ravel()[data["excluded"]] == raster.nodata)
                assert [status.flat[c["id"]] for c in result["cells"]] == [
                    c["status"] for c in result["cells"]
                ]
        features = json.loads(z.read("cells.geojson"))["features"]
        assert len(features) == 5219
        cell = next(f for f in features if f["properties"]["id"] == 4049)
        assert cell["geometry"]["coordinates"] == [[[-2, 46], [-2, 44], [0, 44], [0, 46], [-2, 46]]]
        assert cell["properties"]["pinot_status"] == -1
        assert z.read("annual.csv").count(b"\n") == 44 * 2598 + 1
        rows = list(csv.DictReader(io.StringIO(z.read("checks.csv").decode("utf-8-sig"))))
        assert len(rows) == 4 * (4 + 28)
        assert len([r for r in rows if not r["detail"]]) == 4 * 4
