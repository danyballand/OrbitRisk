import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import season_metrics as metrics

SNAPSHOT = Path(metrics.__file__).with_name("parcel_scenes.zip")


@pytest.mark.parametrize("crop", ["wheat", "wine"])
def test_real_annual_masks_retain_only_full_native_cells(crop):
    with ZipFile(SNAPSHOT) as z:
        sites = json.loads(z.read(crop + ".json"))["sites"]
        assert sites
        for site in sites:
            for scene in site["scenes"]:
                actual = metrics.mask(z, scene, crop)
                assert actual.dtype == np.bool_ and actual.shape == (128, 128)
                bits = np.frombuffer(z.read(f"{crop}/{scene['image_key']}"), dtype=np.uint8)
                fine = np.unpackbits(bits).reshape(256, 256)
                expected = fine[::2, ::2] & fine[1::2, ::2] & fine[::2, 1::2] & fine[1::2, 1::2]
                np.testing.assert_array_equal(actual, expected)
                assert 4 * actual.sum() <= scene["total"]


def test_grid_year_integrity_and_size_checked_before_measurement():
    with ZipFile(SNAPSHOT) as z:
        scene = json.loads(z.read("wheat.json"))["sites"][0]["scenes"][0]
        shifted = scene["transform"].copy()
        shifted[2] += 20
        for change in (
            dict(transform=shifted),
            dict(total=scene["total"] + 1),
            dict(crs=2154),
            dict(year=2027),
            dict(mask_sha256="0" * 64),
        ):
            with pytest.raises(ValueError):
                metrics.mask(z, scene | change, "wheat")
    raw = bytes(8191)
    with ZipFile(io.BytesIO(), "w") as z:
        z.writestr("wheat/" + scene["image_key"], raw)
        with pytest.raises(ValueError):
            metrics.mask(z, scene | dict(mask_sha256=hashlib.sha256(raw).hexdigest()), "wheat")


def bands(n=100):
    mask = np.zeros((128, 128), dtype=bool)
    mask.flat[:n] = True
    red = np.tile([0.1, 0.3], (256, 128))
    nir = np.tile([0.8, 0.2], (256, 128))
    swir = np.full((256, 256), 0.25)
    scl = np.full((256, 256), 4, dtype=np.uint8)
    return mask, red, nir, swir, scl


def test_ratio_of_mean_reflectances_per_cell_then_mean_of_cell_indices():
    mask, red, nir, swir, scl = bands(25)
    # 24 cells have mean red 0.2 and mean NIR 0.5. The final cell has a negative NDVI.
    red[:2, :2], nir[:2, :2], swir[:2, :2], scl[:2, :2] = 0.9, 0.1, 0.3, 6
    scl[:2, 2:4] = 5
    result = metrics.measure(mask, red, nir, swir, scl)
    assert result["status"] == "ok" and result["coverage_pct"] == 100
    assert result["pixels"] == result["valid_pixels"] == 25
    assert result["ndvi"] == pytest.approx((24 * 3 / 7 - 0.8) / 25, abs=1e-6)
    assert result["ndmi"] == pytest.approx((24 / 3 - 0.5) / 25, abs=1e-6)


def test_invalid_subpixels_remove_whole_cells_from_both_indices():
    mask, red, nir, swir, scl = bands()
    red[0, 0] = np.nan
    nir[1, 2] = np.inf
    swir[1, 5] = np.nan
    scl[0, 7] = 9
    red[0, 8] = -0.01
    nir[1, 10] = red[1, 10] = 0
    nir[0, 12] = swir[0, 12] = 0
    scl[8:, :] = 9  # Clouds outside the crop never enter the coverage denominator.
    result = metrics.measure(mask, red, nir, swir, scl)
    assert result == dict(
        pixels=100, valid_pixels=93, coverage_pct=93, ndvi=0.428571, ndmi=0.333333, status="ok"
    )
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "n,clear,status",
    [
        (0, 0, "no_crop"),
        (24, 24, "sparse"),
        (40, 24, "sparse"),
        (50, 0, "cloudy"),
        (50, 29, "cloudy"),
        (50, 30, "ok"),
        (40, 25, "ok"),
    ],
)
def test_quality_limits_do_not_impute_indexes(n, clear, status):
    mask, red, nir, swir, scl = bands(n)
    scl[:2, 2 * clear :] = 8
    result = metrics.measure(mask, red, nir, swir, scl)
    assert result["status"] == status and result["valid_pixels"] == clear
    assert result["coverage_pct"] == (100 * clear / n if n else None)
    assert (result["ndvi"] is None) == (result["ndmi"] is None) == (status != "ok")


def test_mismatched_or_non_boolean_grids_are_rejected():
    mask, red, nir, swir, scl = bands()
    with pytest.raises(ValueError):
        metrics.measure(mask.astype(np.uint8), red, nir, swir, scl)
    with pytest.raises(ValueError):
        metrics.measure(mask, red, nir, swir[::2, ::2], scl)


@pytest.mark.parametrize("n,status", [(0, "no_crop"), (12, "sparse"), (100, "ok")])
def test_maps_separate_clouds_from_other_crops_and_keep_sparse_clear_samples(n, status):
    mask, red, nir, swir, scl = bands(n)
    scl[:2, :2] = 9
    red[:2, 2:4], nir[:2, 2:4], swir[:2, 2:4] = 0.9, 0.1, 0.3
    stats, maps = metrics.measure_maps(mask, red, nir, swir, scl)
    assert stats == metrics.measure(mask, red, nir, swir, scl)
    assert stats["status"] == status
    assert maps.shape == (2, 128, 128) and maps.dtype == np.uint8
    assert np.all(maps[:, ~mask] == 255)
    if n:
        np.testing.assert_array_equal(maps[:, 0, 0], [254, 254])
        np.testing.assert_array_equal(maps[:, 0, 1], [20, 50])
        np.testing.assert_array_equal(maps[:, 0, 2], [143, 133])
        assert np.all((maps < 254).sum(axis=(1, 2)) == stats["valid_pixels"])
    if status == "ok":
        # Rounding the image first would bias both means.
        assert stats["ndvi"] == pytest.approx((98 * 3 / 7 - 0.8) / 99, abs=1e-6)
        assert stats["ndmi"] == pytest.approx((98 / 3 - 0.5) / 99, abs=1e-6)
    else:
        assert stats["ndvi"] is stats["ndmi"] is None


def test_maps_keep_extreme_values_in_cloudy_observations():
    mask, red, nir, swir, scl = bands()
    scl[:2, 4:] = 8
    red[:2, :4], swir[:2, :4] = 0.5, 0.5
    nir[:2, :2] = 0
    red[:2, 2:4] = swir[:2, 2:4] = 0
    stats, maps = metrics.measure_maps(mask, red, nir, swir, scl)
    assert stats["status"] == "cloudy" and stats["valid_pixels"] == 2
    assert stats["ndvi"] is stats["ndmi"] is None
    np.testing.assert_array_equal(maps[:, 0, :3], [[0, 200, 254], [0, 200, 254]])


def test_monthly_means_weight_each_usable_half_equally():
    first = dict(status="ok", ndvi=0.8, ndmi=0.2, valid_pixels=500)
    second = dict(status="ok", ndvi=0.2, ndmi=-0.2, valid_pixels=25)
    cloudy = dict(status="cloudy", ndvi=None, ndmi=None, valid_pixels=0)
    assert metrics.monthly([first, second]) == dict(ndvi=0.5, ndmi=0, count=2)
    assert metrics.monthly([cloudy, second]) == dict(ndvi=0.2, ndmi=-0.2, count=1)
    assert metrics.monthly([]) == metrics.monthly([cloudy]) == dict(ndvi=None, ndmi=None, count=0)


def test_anomalies_use_only_paired_past_years_of_the_same_month():
    def march(year, ndvi, ndmi):
        return dict(year=year, months=[dict(month=3, ndvi=ndvi, ndmi=ndmi)])

    seasons = [
        march(2024, 0.7, 0),
        march(2018, 0.4, -0.5),
        march(2025, 0.9, 0.3),
        march(2019, None, None),
        march(2020, 0.6, 0.1),
        march(2021, 0.1, None),
    ]
    seasons[1]["months"].append(dict(month=4, ndvi=0.9, ndmi=0.5))
    metrics.anomalies(seasons)
    assert [s["year"] for s in seasons] == [2024, 2018, 2025, 2019, 2020, 2021]
    march24 = seasons[0]["months"][0]
    assert march24["baseline_years"] == 2
    assert march24["ndvi_delta"] == march24["ndmi_delta"] == 0.2
    assert seasons[2]["months"][0]["baseline_years"] == 3
    assert seasons[4]["months"][0]["ndvi_delta"] is None
    assert seasons[5]["months"][0]["ndmi_delta"] is None
    seasons[2]["months"][0].update(ndvi=-1, ndmi=-1)
    metrics.anomalies(seasons)
    assert march24["ndvi_delta"] == march24["ndmi_delta"] == 0.2
    with pytest.raises(ValueError):
        metrics.anomalies([seasons[0], seasons[0]])
