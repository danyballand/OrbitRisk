"""Cross-check the pinned supplemental May windows, dates and masks offline."""

import hashlib
import json
from copy import deepcopy
from datetime import date
from zipfile import ZipFile

import numpy as np
import pytest
from rasterio.io import MemoryFile
from shapely.geometry import Point, shape

from orbitrisk.catalog import (
    coverage,
    network_collect,
    network_imagery,
    risks_sentinel,
    vine_collect,
)


def test_new_windows_are_disjoint_fixed_sites_in_their_departments():
    data = network_imagery.report()
    assert len(data["sites"]) == 25
    assert set(network_collect.SITES).isdisjoint(vine_collect.CENTRES)
    with ZipFile(coverage.SNAPSHOT) as z:
        geo = json.loads(z.read("boundaries.geojson"))
    polygons = {f["properties"]["code"]: shape(f["geometry"]) for f in geo["features"]}
    for site in data["sites"]:
        assert polygons[site["code"]].contains(Point(site["lon"], site["lat"]))
        assert [r["year"] for r in site["years"]] == list(range(2018, 2026))
        assert len({tuple(r["transform"]) for r in site["years"]}) == 1
        for row in site["years"]:
            assert row["mask_year"] == row["rpg"]["year"] == row["year"] - 2
            assert row["rpg"]["published"] is None
            assert row["pixels"] >= 25


def test_reject_shifted_grid_and_false_mask_year():
    site = network_imagery.report()["sites"][0]
    row = site["years"][0]
    shifted = deepcopy(row)
    shifted["transform"][2] += 20
    for bad in (shifted, row | dict(mask_year=row["year"] - 1)):
        with pytest.raises(ValueError, match="Grille"):
            network_imagery._check_zone(site["code"], bad, row["year"])


def test_archive_clarity_dates_and_no_unpublished_inputs():
    table = network_imagery.load()
    summary = network_imagery.report()["summary"]
    assert summary["with_clear"] == len(table)
    assert sum(map(len, table.values())) == summary["clear"]
    timely = 0
    for (code, year, m), shots in table.items():
        assert m == 5 and len(shots) in (1, 2)
        assert all(t["valid_pixels"] >= max(25, 0.6 * t["pixels"]) for t in shots)
        cutoff = date(year, 7, 1)
        dated = risks_sentinel.project(table, code, year, 7, cutoff, True)
        expected = [t for t in shots if t["available"] < cutoff.isoformat()]
        assert (dated["shots"] if dated else []) == expected
        timely += bool(dated)
        assert not risks_sentinel.project(table, code, year, 6, date(year, 6, 1), False)
    assert timely == summary["with_timely"]


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")
def test_network_thumbnail_matches_the_archived_mask():
    proof = risks_sentinel.project(network_imagery.load(), "16", 2025, 7, date(2025, 7, 1), True)
    shot = proof["preview"]
    with ZipFile(network_imagery.SNAPSHOT) as z:
        mask = z.read(shot["mask_key"])
    assert hashlib.sha256(mask).hexdigest() == shot["mask_sha256"]
    cells = np.unpackbits(np.frombuffer(mask, dtype=np.uint8)).reshape(128, 128)
    for index in ("ndvi", "ndmi"):
        with MemoryFile(network_imagery.image(shot, index)) as mem, mem.open() as src:
            assert src.read().shape == (4, 128, 128)
            assert np.array_equal(src.read(4) > 0, cells)
    with pytest.raises(ValueError, match="modifié"):
        network_imagery.image(shot | dict(sha256="0" * 64), "ndvi")


def test_replay_the_two_halves_before_cloud_and_publication_filters():
    data = network_imagery.report()
    assert data["summary"]["shots"] == 400
    with ZipFile(network_imagery.SNAPSHOT) as z:
        sources = json.loads(z.read("sources.json"))
    for site in data["sites"]:
        for row in site["years"]:
            assert [s["half"] for s in row["shots"]] == [1, 2]
            for shot in row["shots"]:
                first = shot["half"] == 1
                centre = 8 if first else 23
                expected = min(
                    (
                        c["cloud_cover"],
                        abs(date.fromisoformat(c["date"]).day - centre),
                        c["scene_id"],
                    )
                    for c in row["candidates"]
                    if (date.fromisoformat(c["date"]).day <= 15) == first
                )
                assert shot["scene_id"] == expected[2]
                source = sources[shot["scene_id"]]
                assert source["cloud_cover"] == expected[0]
                assert source["date"] == shot["date"]
                assert shot["date"][:7] == f"{row['year']}-05"
                assert (
                    set(shot["bands_sha256"])
                    == set(source["assets"])
                    == {"red", "nir", "swir16", "scl"}
                )
