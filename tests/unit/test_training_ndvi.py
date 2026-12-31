"""Offline tests for decoding and pooling the monthly MODIS display classes."""

import hashlib
import json
import math
import warnings
from unittest.mock import Mock

import numpy as np
import pytest
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile
from shapely.geometry import MultiPolygon, box

from orbitrisk.catalog import training_ndvi as ndvi

XML = b"""<ColorMaps><ColorMap><Entries>
<ColorMapEntry rgb="0,26,105" transparent="true" ref="0" value="[-0.3,-0.2)"/>
<ColorMapEntry rgb="225,225,225" transparent="true" ref="1" value="[-0.2,0.0001)"/>
<ColorMapEntry rgb="9,9,9" transparent="false" ref="2" value="[0.295,0.305)"/>
<ColorMapEntry rgb="12,17,45" transparent="false" ref="3" value="[0.695,0.705)"/>
</Entries></ColorMap></ColorMaps>"""
COLORS = {0: (0, 26, 105, 0), 1: (225, 225, 225, 0), 2: (9, 9, 9, 255), 3: (12, 17, 45, 255)}


def png(index=2, colors=COLORS, side=512):
    pixels = np.full((side, side), index, dtype="uint8")
    pixels[0, :2] = [0, 1]
    with warnings.catch_warnings(), MemoryFile() as image:
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with image.open(driver="PNG", width=side, height=side, count=1, dtype="uint8") as file:
            file.write(pixels, 1)
            file.write_colormap(1, colors)
        return image.read()


@pytest.fixture
def fetch(monkeypatch, tmp_path):
    monkeypatch.setattr(ndvi, "ROOT", tmp_path)
    monkeypatch.setattr(ndvi, "COLORMAP_SHA256", hashlib.sha256(XML).hexdigest())
    monkeypatch.setattr(ndvi, "LAST", ndvi.FIRST)
    monkeypatch.setattr(ndvi, "MONTHS", (1, 6))
    north, south, empty = png(2), png(3), png(0)

    def download(url):
        if url == ndvi.COLORMAP:
            return XML
        if "2009-06" in url:
            return empty
        return north if url.endswith("/5/4/20.png") else south

    mock = Mock(side_effect=download)
    monkeypatch.setattr(ndvi, "_download", mock)
    return mock


def test_classes_use_midpoints_and_reject_incompatible_legend_png_or_colors(fetch):
    with pytest.raises(ValueError, match="Légende"):
        ndvi._palette(XML + b" ")
    palette = ndvi._palette(XML)
    actual = ndvi._decode(png(), palette)
    np.testing.assert_allclose(actual[0, :3], [np.nan, np.nan, 0.3])
    for bad in [
        png(4, colors=COLORS | {4: (1, 2, 3, 255)}),
        png(colors=COLORS | {2: (9, 9, 8, 255)}),
        png(colors=COLORS | {1: (225, 225, 225, 255)}),
    ]:
        with pytest.raises(ValueError, match="Palette"):
            ndvi._decode(bad, palette)
    with pytest.raises(ValueError, match="Format"):
        ndvi._decode(png(side=16), palette)


def test_weighted_coverage_across_tiles_retains_low_support_and_missing_values(fetch, tmp_path):
    # Three northern and four southern centres, with two transparent pixels per part.
    step = ndvi.STEP
    zone = MultiPolygon([box(0, 54 - step, 3 * step, 54), box(0, 45 - step, 4 * step, 45)])
    result = ndvi.collect({"01": zone})
    a, b = result["records"]
    north, south = [math.cos(math.radians(lat - step / 2)) for lat in (54, 45)]
    assert a == dict(
        department="01",
        year=2009,
        month=1,
        samples=3,
        coverage=pytest.approx(100 * (north + 2 * south) / (3 * north + 4 * south), abs=1e-6),
        ndvi=pytest.approx((0.3 * north + 1.4 * south) / (north + 2 * south), abs=1e-6),
        pair_samples=0,
        pair_coverage=None,
        delta=None,
    )
    # The fixture has no May. Never substitute January as the comparison month.
    assert b == dict(
        department="01",
        year=2009,
        month=6,
        samples=0,
        coverage=0,
        ndvi=None,
        pair_samples=0,
        pair_coverage=None,
        delta=None,
    )
    meta = result["meta"]
    assert meta["sample_step_deg"] == step
    assert meta["palette"] == dict(url=ndvi.COLORMAP, sha256=hashlib.sha256(XML).hexdigest())
    assert len(meta["requests"]) == 4
    assert meta["requests"][0]["url"].endswith("/2009-01-01/1km/5/4/20.png")
    assert meta["requests"][0]["sha256"] == hashlib.sha256(png(2)).hexdigest()
    json.dumps(result, allow_nan=False)
    assert ndvi.collect({"01": zone}) == result
    assert fetch.call_count == 5
    next(tmp_path.glob("*.png")).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Empreinte"):
        ndvi.collect({"01": zone})


def test_all_dates_codes_and_pixels_with_no_support(fetch):
    result = ndvi.collect({"2B": box(2, 46, 3, 47), "2A": box(0, 45, 0.0001, 45.0001)})
    rows = result["records"]
    assert [(r["department"], r["month"]) for r in rows] == [
        ("2A", 1),
        ("2A", 6),
        ("2B", 1),
        ("2B", 6),
    ]
    assert rows[0]["coverage"] is None and rows[0]["ndvi"] is None
    assert rows[2]["coverage"] == 100 and rows[2]["samples"] > 0
    assert rows[2]["ndvi"] == 0.3


def test_monthly_delta_uses_only_common_centres_across_tiles(monkeypatch):
    january = ([0.2, 0.6, np.nan], [0.6, np.nan, 0.3, 0.2])
    february = ([0.4, np.nan, 0.9], [0.5, 0.9, 0.4, np.nan])
    march = ([np.nan, 0.8, np.nan], [np.nan, np.nan, np.nan, 0.6])

    def read(name, url, decode):
        if url == ndvi.COLORMAP:
            return None, {}
        month = int(name[5:7])
        values = (january, february, march)[month - 1]
        points = values[0] if url.endswith("/5/4/20.png") else values[1]
        tile = np.full((ndvi.SIDE, ndvi.SIDE), np.nan)
        tile[0, : len(points)] = points
        return tile, {}

    monkeypatch.setattr(ndvi, "_read", read)
    monkeypatch.setattr(ndvi, "LAST", ndvi.FIRST + 1)
    monkeypatch.setattr(ndvi, "MONTHS", (1, 2, 3))
    step = ndvi.STEP
    zone = MultiPolygon([box(0, 54 - step, 3 * step, 54), box(0, 45 - step, 4 * step, 45)])
    result = ndvi.collect({"01": zone})
    a, b, c, next_january, *_ = result["records"]
    north, south = [math.cos(math.radians(lat - step / 2)) for lat in (54, 45)]
    assert a["samples"] == b["samples"] == 5
    assert b["pair_samples"] == 3
    assert b["pair_coverage"] == pytest.approx(
        100 * (north + 2 * south) / (3 * north + 4 * south), abs=1e-6
    )
    # Southern changes cancel. Two additional valid centres per month are unpaired.
    assert b["delta"] == pytest.approx(0.2 * north / (north + 2 * south), abs=1e-6)
    assert b["delta"] != pytest.approx(b["ndvi"] - a["ndvi"])
    assert c["samples"] == 2 and c["ndvi"] is not None
    assert c["pair_samples"] == 0 and c["pair_coverage"] == 0 and c["delta"] is None
    for row in (a, next_january):
        assert row["pair_samples"] == 0
        assert row["pair_coverage"] is None and row["delta"] is None
    json.dumps(result, allow_nan=False)


def test_reject_bad_inputs_before_download_and_do_not_cache_failed_responses(fetch, tmp_path):
    for zones in [{}, {"20": box(0, 46, 1, 47)}, {"01": box(-20, 30, 0, 45)}]:
        with pytest.raises(ValueError, match="Contours"):
            ndvi.collect(zones)
    fetch.assert_not_called()
    fetch.side_effect = lambda url: b"x" * (ndvi.MAX_BYTES + 1)
    with pytest.raises(ValueError, match="volumineuse"):
        ndvi.collect({"01": box(0, 45, 1, 46)})
    assert not list(tmp_path.iterdir())
