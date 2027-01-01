"""The support of a paired change must not move with crop rotations or clouds."""

import csv
import hashlib
import io
import json
from collections import Counter
from copy import deepcopy
from zipfile import ZipFile

import numpy as np
import pytest
from rasterio.io import MemoryFile

from orbitrisk.catalog import harvest, parcel_scenes
from orbitrisk.catalog import parcel_change as archive
from orbitrisk.timeseries import parcel_change as change

DATES = ["2024-05-01", "2025-05-11"]


@pytest.mark.parametrize(
    "difference,status", [(-15, "drop"), (-14, "stable"), (14, "stable"), (15, "rise")]
)
def test_exact_threshold_on_the_paired_population(difference, status):
    ndvi = np.full((2, 100), 150, dtype=np.uint8)
    ndvi[1, :70] = 150 + difference
    # Annual averages include non-comparable cells. Their contrast must not
    # replace the paired calculation, even when both pass the quality checks.
    ndvi[0, 70:90] = 255
    ndvi[1, 90:] = 0
    masks = np.ones_like(ndvi)
    masks[1, 90:] = 2
    before, after = change.series("wine", DATES, ndvi, masks)
    assert before["status"] == "initial"
    assert after["common"] == 70 and after["status"] == status
    assert after["before"] == 0.5 and after["delta"] == difference / 100
    assert after["after"] != after["ndvi"] and after["day_gap"] == 10
    ndvi[1, 69] = 255
    assert change.series("wine", DATES, ndvi, masks)[1]["status"] == "unavailable"


def test_rotation_is_an_rpg_observation_even_without_cloud_free_imagery():
    ndvi = np.full((2, 100), 255, dtype=np.uint8)
    masks = np.zeros_like(ndvi)
    masks[0, :70] = 2
    masks[1, :] = 1
    row = change.series("wine", DATES, ndvi, masks)[1]
    assert row["status"] == "rotation" and row["dominant"] == "wine" and row["pixels"] == 0
    assert row["before"] is row["after"] is row["delta"] is row["ndvi"] is None
    masks[0, 69] = 0
    initial, row = change.series("wine", DATES, ndvi, masks)
    assert initial["dominant"] is None and row["status"] == "unknown"
    assert row["delta"] is None


def test_separate_small_footprints_from_an_excessive_gap_in_dates():
    ndvi = np.zeros((2, 25), dtype=np.uint8)
    masks = np.ones_like(ndvi)
    assert change.series("wine", DATES, ndvi, masks)[1]["status"] == "stable"
    small = change.series("wine", DATES, ndvi[:, :24], masks[:, :24])[1]
    assert small["status"] == "unavailable" and small["ndvi"] is None
    late = change.series("wine", [DATES[0], "2025-05-12"], ndvi, masks)[1]
    assert late["ndvi"] == -1 and late["common"] == 25
    assert late["status"] == "unavailable" and late["delta"] is None


def test_no_bridge_over_a_missing_year_or_inconsistent_product():
    ndvi = np.zeros((2, 25), dtype=np.uint8)
    masks = np.ones_like(ndvi)
    with pytest.raises(ValueError):
        change.series("wine", [DATES[0], "2026-05-04"], ndvi, masks)
    with pytest.raises(ValueError):
        change.series("wine", DATES, ndvi, masks[:, :24])
    ndvi[0, 0] = 201
    with pytest.raises(ValueError):
        change.series("wine", DATES, ndvi, masks)
    site = deepcopy(archive.sources()["28"])
    for crop in site:
        site[crop]["scenes"][0]["transform"][2] += 10
    with ZipFile(parcel_scenes.SNAPSHOT) as z, pytest.raises(ValueError, match="alignées"):
        archive.stack(z, site)


@pytest.mark.parametrize("crop", harvest.LABELS)
def test_all_field_histories_are_disjoint_and_match_the_reference(crop):
    report = archive.report(crop)
    original = {s["department"]: s["scenes"][-1] for s in parcel_scenes.report(crop)["sites"]}
    assert report["years"] == list(range(2018, 2026))
    counts = Counter()
    assert {s["department"] for s in report["sites"]} == {
        k for k, s in original.items() if s["total"]
    }
    for site in report["sites"]:
        last = original[site["department"]]
        assert sum(p["total"] for p in site["parcels"]) == last["total"]
        for p, original_field in zip(site["parcels"], last["parcels"], strict=True):
            for k in ("path", "id", "total", "code"):
                assert p[k] == original_field[k]
            series = p["seasons"]
            assert [r["year"] for r in series] == report["years"]
            assert series[-1]["share_pct"] == 100 and series[-1]["dominant"] == crop
            assert series[-1]["pixels"] == original_field["pixels"]
            if series[-1]["ndvi"] is not None:
                # The portable grid stores NDVI rounded to 0.01.
                assert abs(series[-1]["ndvi"] - original_field["ndvi"]) <= 0.005001
            for i, r in enumerate(series):
                counts[r["status"]] += 1
                if i == 0:
                    assert r["status"] == "initial" and r["previous"] is None
                    continue
                prev = series[i - 1]
                assert r["previous"] == prev["date"]
                if r["status"] in ("drop", "rise", "stable"):
                    assert r["dominant"] == prev["dominant"] and r["dominant"]
                    assert r["common"] >= 25 and 10 * r["common"] >= 7 * p["total"]
                    assert r["day_gap"] <= 10
                    assert r["delta"] == pytest.approx(r["after"] - r["before"], abs=1.1e-6)
                else:
                    assert r["reason"] and r["delta"] is None
                    if r["status"] == "rotation":
                        assert r["dominant"] and prev["dominant"]
                        assert r["dominant"] != prev["dominant"]
    assert sum(counts.values()) == report["summary"]["total"]
    for k in change.STATUSES:
        assert counts[k] == report["summary"][k] == sum(t[k] for t in report["annual"].values())


def test_independent_reconstruction_from_exported_geotiff():
    crop = "maize"
    with ZipFile(io.BytesIO(archive.bundle(crop))) as z:
        hashes = json.loads(z.read("sha256.json"))
        assert set(hashes) == set(z.namelist()) - {"sha256.json"}
        for k, expected in hashes.items():
            assert hashlib.sha256(z.read(k)).hexdigest() == expected
        data = json.loads(z.read("manifest.json"))
        assert data == archive.report(crop)
        rows = list(csv.DictReader(io.StringIO(z.read("observations.csv").decode())))
        assert len(rows) == data["summary"]["total"]
        changes = list(csv.DictReader(io.StringIO(z.read("changes.csv").decode())))
        assert len(changes) == sum(data["summary"][s] for s in ("drop", "rise", "rotation"))
        row = next(
            r
            for r in changes
            if r["department"] == "89" and r["id"] == "9800892" and r["year"] == "2025"
        )
        assert row["previous_dominant"] == row["dominant"] == "maize"
        with MemoryFile(z.read("rasters/89.tif")) as src, src.open() as img:
            assert img.count == 17 and img.res == (10, 10) and img.crs
            assert img.scales[1] == 0.01 and img.offsets[1] == -1
            label, prev, old, cur, new = img.read([1, 14, 15, 16, 17])
            inside = label == int(row["field"])
            crop_id = data["policy"]["crop_ids"][crop]
            paired = (
                inside
                & (old == crop_id)
                & (new == crop_id)
                & (prev != img.nodata)
                & (cur != img.nodata)
            )
            assert int(inside.sum()) == int(row["total"])
            assert int(paired.sum()) == int(row["common"]) == 804
            delta = (cur[paired].mean() - prev[paired].mean()) / 100
            assert float(row["delta"]) == pytest.approx(delta, abs=0.5e-6)
            assert row["status"] == "drop" and delta < -0.15
