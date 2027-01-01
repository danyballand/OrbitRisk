"""Audit N−2 masks without using the later declarations in image selection."""

from datetime import date
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import dated_rotation as rotation
from orbitrisk.catalog import fields, harvest, parcel_scenes
from orbitrisk.catalog.parcel_sites import SITES


@pytest.mark.parametrize(
    ("proxy", "current", "precision", "recall", "iou"),
    [
        ([0, 0, 0, 0], [0, 0, 0, 0], None, None, None),
        ([1, 0, 0, 0], [0, 0, 0, 0], 0, None, 0),
        ([0, 0, 0, 0], [0, 0, 1, 0], None, 0, 0),
        ([1, 0, 0, 0], [0, 0, 1, 0], 0, 0, 0),
        ([1, 1, 1, 0], [0, 0, 1, 1], 1 / 3, 1 / 2, 1 / 4),
    ],
)
def test_empty_masks_have_no_artificial_accuracy(proxy, current, precision, recall, iou):
    result = rotation._overlap(np.array(proxy, bool), np.array(current, bool))
    assert (result["precision"], result["recall"], result["iou"]) == (precision, recall, iou)


@pytest.mark.parametrize(
    ("size", "clear", "status"),
    [
        (0, 0, "no_crop"),
        (24, 24, "sparse"),
        (25, 25, "ok"),
        (50, 29, "cloudy"),
        (50, 30, "ok"),
    ],
)
def test_both_quality_thresholds_apply_to_previous_crop_only(size, clear, status):
    proxy = np.arange(100) < size
    visible = (np.arange(100) < clear) | ~proxy
    assert rotation._quality(proxy, visible) == (clear, status)


def test_late_unknown_and_missing_editions_never_read_any_pixels(monkeypatch):
    def forbidden(*args):
        pytest.fail("No eligible image at the cutoff.")

    monkeypatch.setattr(fields, "_grid", forbidden)
    data = fields.report("wheat")
    campaign = data["sites"][0]["seasons"][-1]
    cutoff = date(campaign["year"], 7, 1)
    proxy = np.ones((128, 128), bool)
    (may,) = [m for m in campaign["months"] if m["month"] == 5]
    first, second = may["shots"]
    stamp = dict(scene_id=first["scene_id"], date=first["date"], available=cutoff.isoformat())
    editions = {first["scene_id"]: stamp}
    with ZipFile(fields.SNAPSHOT) as archive:
        result = rotation._observations(archive, campaign, proxy, editions, cutoff)
        assert result["available_windows"] == result["usable_windows"] == 0
        assert result["status_1"] == "late" and result["status_2"] == "undated"
        assert result["clear_pixels_1"] is result["clear_pixels_2"] is None
        stamp["available"] = None
        missing = {
            "months": [{"month": 5, "shots": [first, dict(second, scene_id=None, date=None)]}]
        }
        result = rotation._observations(archive, missing, proxy, editions, cutoff)
        assert (result["status_1"], result["status_2"]) == ("undated", "missing")
        stamp["date"] = second["date"]
        with pytest.raises(ValueError, match="Version Sentinel"):
            rotation._observations(archive, campaign, proxy, editions, cutoff)


def _from_rpg(archive, crop, code, year):
    packed = archive.read(f"{crop}/{code}-{year}")
    raw = np.unpackbits(np.frombuffer(packed, np.uint8)).reshape(256, 256)
    return (raw[::2, ::2] & raw[1::2, ::2] & raw[::2, 1::2] & raw[1::2, 1::2]).astype(bool)


def test_fixed_sample_and_independent_reconstruction_from_original_rpg():
    # Synthetic availability to exercise all existing scenes without a network or local cache.
    editions = {
        s["scene_id"]: dict(scene_id=s["scene_id"], date=s["date"], available=s["date"])
        for crop in harvest.LABELS
        for site in fields.report(crop)["sites"]
        for season in site["seasons"]
        for m in season["months"]
        if m["month"] == 5
        for s in m["shots"]
        if s["scene_id"]
    }
    usable_without_crop = 0
    with ZipFile(parcel_scenes.SNAPSHOT) as rpg, ZipFile(fields.SNAPSHOT) as archive:
        for crop in harvest.LABELS:
            rows = rotation.audit(crop, editions=editions)
            assert len(rows) == 120
            assert {(r["department"], r["year"]) for r in rows} == {
                (code, y) for code in SITES for y in range(2022, 2026)
            }
            for row in rows:
                assert row["crop"] == crop and not row["verified_rpg_version"]
                code, y = row["department"], row["year"]
                assert row["mask_year"] == y - 2
                proxy = _from_rpg(rpg, crop, code, y - 2)
                current = _from_rpg(rpg, crop, code, y)
                assert row["proxy_pixels"] == proxy.sum()
                assert row["current_pixels"] == current.sum()
                assert row["intersection_pixels"] == (proxy & current).sum()
                assert row["union_pixels"] == (proxy | current).sum()
                usable = 0
                for h in (1, 2):
                    raw = archive.read(f"images/{code}-{y}/5-{h}")
                    maps = np.frombuffer(raw, np.uint8).reshape(2, 128, 128)
                    n = int(np.sum(proxy & (maps < 201).all(axis=0)))
                    assert row[f"clear_pixels_{h}"] == n
                    usable += int(n >= 25 and 5 * n >= 3 * proxy.sum())
                assert row["usable_windows"] == usable
                if usable and not current.any():
                    usable_without_crop += 1
    assert usable_without_crop > 0
