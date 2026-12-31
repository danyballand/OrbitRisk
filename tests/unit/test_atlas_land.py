import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import box

from orbitrisk.catalog import atlas_land as atlas


def test_atlas_uses_same_centres_in_all_years_and_distinguishes_gaps():
    images = [
        np.array([[5, 5, 0, 0, 5, 5], [1, 2, 0, 0, 5, 5]], dtype="uint8"),
        np.array([[7, 10, 7, 1, 5, 5], [1, 5, 5, 5, 5, 5]], dtype="uint8"),
    ]
    inside = np.array(
        [[True, True, True, True, False, False], [True, False, True, True, False, False]]
    )
    result = atlas._shares(images, inside, 2)
    assert result["samples"].tolist() == [[2, 0, 0]]
    np.testing.assert_allclose(result["coverage"], [[200 / 3, 0, np.nan]])
    np.testing.assert_array_equal(result["crop"][:, 0, 0], [50, 0])
    np.testing.assert_array_equal(result["built"][:, 0, 0], [0, 50])
    np.testing.assert_array_equal(result["water"][:, 0, 0], [50, 50])
    assert np.isnan(result["water"][:, :, 1:]).all()


def test_atlas_tiles_at_seams_southern_hemisphere_and_special_bands():
    assert atlas._tiles(box(-0.1, 47.9, 0.1, 48.1)) == ["30T", "31T", "30U", "31U"]
    assert atlas._tiles(box(-51.5, -29.3, -51.4, -29.2)) == ["22J"]
    assert atlas._tiles(box(-130, 59, -129, 60)) == ["09V"]
    assert atlas._tiles(box(2.9, 60, 3.2, 61)) == ["31V", "32V"]
    assert atlas._tiles(box(8.9, 81, 9.1, 82)) == ["31X", "33X"]


def test_atlas_cached_overviews_and_north_first_grid(monkeypatch, tmp_path):
    monkeypatch.setattr(atlas, "ROOT", tmp_path)
    step = 1 / 30
    side = 23
    zone = box(-1, 46 - 2 * step, -1 + 2 * step, 46)
    affine = from_origin(-1, 46, step / side, step / side)

    def fetch(tile, year):
        assert tile == "30T"
        image = np.full((2 * side, 2 * side), 1, dtype="uint8")
        image[:side, :side] = 5 if year == 2017 else 7
        return image, affine, 4326

    monkeypatch.setattr(atlas, "_fetch", fetch)
    args = zone, -1, 46, step, 2, 2, [2023, 2017], lambda msg: None
    result = atlas.land(*args)
    assert result["samples"].tolist() == [[529, 529], [529, 529]]
    assert result["coverage"].tolist() == [[100, 100], [100, 100]]
    assert result["crop"].dtype == np.float64
    assert result["crop"].tolist() == [[[0, 0], [0, 0]], [[100, 0], [0, 0]]]
    np.testing.assert_array_equal(result["water"][0], [[0, 100], [100, 100]])
    monkeypatch.setattr(atlas, "_fetch", lambda *a: pytest.fail("Unexpected network read"))
    np.testing.assert_array_equal(result["built"], atlas.land(*args)["built"])
    path = next(tmp_path.glob("*.npz"))
    with np.load(path, allow_pickle=False) as data:
        content = dict(data)
    content["data"][0, 0] = 11
    np.savez_compressed(path, **content)
    with pytest.raises(ValueError, match="incohérent"):
        atlas.land(*args)


def test_atlas_missing_tiles_and_clouds_do_not_overwrite_seams(monkeypatch):
    affine = from_origin(-0.02, 46, 0.01, 0.01)

    def overview(tile, year):
        if tile == "30U":
            return None
        row = [5, 7, 0, 0] if tile == "30T" else [0, 10, 1, 1]
        return np.array([row], dtype="uint8"), affine, 4326

    monkeypatch.setattr(atlas, "_overview", overview)
    data = atlas._raster(["30T", "31T", "30U"], 2023, (1, 4), affine)
    assert data.tolist() == [[5, 7, 1, 1]]


def test_atlas_rejects_bad_period_and_oversized_grid():
    zone = box(0, 0, 1, 1)
    with pytest.raises(ValueError, match="Années"):
        atlas.land(zone, 0, 1, 0.1, 10, 10, [2024], lambda msg: None)
    with pytest.raises(ValueError, match="Grille"):
        atlas.land(zone, 0, 1, 0.001, 1000, 1000, [2023], lambda msg: None)
