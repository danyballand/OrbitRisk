"""Synthetic 10 m windows. Only the input parcels are expressed in Lambert-93."""

import json

import numpy as np
import pytest
import shapely
from pyproj import Transformer
from rasterio.transform import Affine
from shapely.affinity import affine_transform
from shapely.geometry import box, mapping

from orbitrisk.catalog import parcel_masks as masks

GRID = Affine(10, 0, 391020, 0, -10, 5343040)
EPSG = 32631
TO_LAMBERT = Transformer.from_crs(EPSG, 2154, always_xy=True)


def parcel(key, pixels, crop="wheat"):
    utm = affine_transform(pixels, GRID.to_shapely())
    lambert = shapely.transform(
        utm, lambda xy: np.column_stack(TO_LAMBERT.transform(xy[:, 0], xy[:, 1]))
    )
    return dict(
        id=key, code="BTH" if crop == "wheat" else "VRC", crop=crop, geometry=mapping(lambert)
    )


@pytest.fixture
def frame(monkeypatch):
    monkeypatch.setattr(masks, "SIZE", 16)
    return lambda parcels: masks.interiors(parcels, EPSG, GRID)


def test_reproject_then_erode_field_boundaries_and_holes_before_window_clipping(frame):
    field = box(-4, -4, 20, 20).difference(box(6, 6, 10, 10))
    selected, labels = frame(
        [
            parcel("outside", box(18, 1, 25, 10)),
            parcel("narrow", box(0, 0, 1, 10)),
            parcel("main", field),
        ]
    )
    assert [r["id"] for r in selected] == ["main"]
    assert selected[0]["path"].count("M") == 2  # Window outline and hole.
    expected = np.ones((16, 16), dtype=np.int32)
    expected[5:11, 5:11] = 0
    np.testing.assert_array_equal(labels, expected)
    assert labels.dtype == np.int32
    empty, blank = frame([])
    assert not empty and not blank.any()


def test_overlaps_are_excluded_independently_of_order_and_crop(frame):
    left = parcel("A", box(0, 0, 10, 10))
    right = parcel("B", box(6, 0, 16, 10), "wine")
    expected = np.zeros((16, 16), dtype=np.int32)
    expected[1:9, 1:7] = 1
    expected[1:9, 9:15] = 2
    for fields in ([left, right], [right, left]):
        selected, labels = frame(fields)
        ids = np.array([0] + [1 if r["id"] == "A" else 2 for r in selected])
        np.testing.assert_array_equal(ids[labels], expected)
    _, duplicate = frame([left, parcel("C", box(0, 0, 10, 10))])
    assert not duplicate.any()


def test_pixel_weighted_ndvi_preserves_field_ids_and_support_under_clouds():
    fields = [
        dict(id="A", code="BTH", crop="wheat", path="a"),
        dict(id="vine", code="VRC", crop="wine", path="b"),
        dict(id="cloud", code="BTP", crop="wheat", path="c"),
        dict(id="B", code="BTH", crop="wheat", path="d"),
    ]
    labels = np.zeros((20, 20), dtype=np.int32)
    labels[:5] = 1
    labels[5:10] = 2
    labels[10:12] = 3
    labels[12:17] = 4
    values = np.array([-0.2, 0.2, 0.1, 0.3, 0.8])[labels]
    values[0] = np.inf
    values[10:12] = np.nan
    obs, packed = masks.measure(values, labels, fields, "wheat")
    json.dumps(obs, allow_nan=False)
    assert obs["eligible"] and obs["reason"] is None
    assert (obs["total"], obs["pixels"], obs["clear_pct"]) == (240, 180, 85)
    assert obs["crop_ndvi"] == pytest.approx((80 * 0.2 + 100 * 0.8) / 180, abs=1e-6)
    assert obs["ndvi"] == pytest.approx(
        (80 * 0.2 + 100 * 0.8 + 100 * 0.1 - 60 * 0.2) / 340, abs=1e-6
    )
    assert obs["parcels"] == [
        dict(id="A", code="BTH", path="a", total=100, pixels=80, ndvi=0.2),
        dict(id="cloud", code="BTP", path="c", total=40, pixels=0, ndvi=None),
        dict(id="B", code="BTH", path="d", total=100, pixels=100, ndvi=0.8),
    ]
    bits = np.unpackbits(np.frombuffer(packed, dtype=np.uint8)).reshape(labels.shape)
    np.testing.assert_array_equal(bits, np.isin(labels, [1, 3, 4]))
    missing, same = masks.measure(np.full_like(values, np.nan), labels, fields, "wheat")
    assert same == packed and not missing["eligible"] and missing["pixels"] == 0
    assert missing["ndvi"] is missing["crop_ndvi"] is None
    wine, vine_mask = masks.measure(values, labels, fields, "wine")
    assert wine["ndvi"] == obs["ndvi"] and wine["crop_ndvi"] == 0.1 and vine_mask != packed
    absent, blank = masks.measure(values, labels, fields, "maize")
    assert absent["ndvi"] == obs["ndvi"] and absent["crop_ndvi"] is None
    assert not absent["eligible"] and not any(blank)


def test_window_coverage_crop_coverage_and_sample_floor_are_independent():
    assert masks.quality(0, 0, 1) is not None
    assert "zone" in masks.quality(200, 200, 0.699)
    assert "culture" in masks.quality(200, 139, 1)
    assert "100" in masks.quality(99, 99, 1)
    assert masks.quality(200, 140, 0.7) is None
    assert masks.quality(100, 100, 0.7) is None
