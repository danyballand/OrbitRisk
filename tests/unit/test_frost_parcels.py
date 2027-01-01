"""Verify the annual RPG labels against the original vineyard supports."""

import gzip
import hashlib
import io
import json
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import frost_parcels as fp
from orbitrisk.catalog import wine_calendar


def _window():
    grid = fp.vine_masks._window("33", 2022, 0)
    mask = np.zeros(fp.SHAPE, dtype=bool)
    mask[0, :3] = True
    window = dict(
        mask_key="masks/33-2022-0",
        position=0,
        crs=grid["crs"],
        transform=[20, 0, grid["transform"][2], 0, -20, grid["transform"][5]],
        parcels=3,
        pixels=3,
        mask_sha256=hashlib.sha256(np.packbits(mask).tobytes()).hexdigest(),
    )
    return window, mask


def _mock_interiors(monkeypatch, tmp_path):
    parcels = [dict(id=str(n), code="VRC", crop="wine") for n in (412, 137, 913)]
    source = dict(year=2022, selected=len(parcels), crs="EPSG:2154")
    data = dict(year=2022, centre=list(fp.SITES["33"][1:]), parcels=parcels, source=source)
    path = tmp_path / "33-2022" / "rpg.json.gz"
    path.parent.mkdir()
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    monkeypatch.setattr(fp.parcel_collect, "ROOT", tmp_path)
    monkeypatch.setattr(fp, "_sources", lambda: {"masks/33-2022-0": source})
    # Two homogeneous cells surround a mixed one. Parcel 137 has no complete cell.
    raster = np.zeros((256, 256), dtype=np.int32)
    raster[:2, :6] = [1, 1, 1, 2, 3, 3]
    monkeypatch.setattr(fp.parcel_masks, "interiors", lambda rows, epsg, grid: (rows, raster))
    return raster


def test_cache_raster_and_drop_mixed_cell(monkeypatch, tmp_path):
    window, mask = _window()
    _mock_interiors(monkeypatch, tmp_path)
    grid, ids = fp.labels("33", 2024, window, mask)
    assert ids == ["", "412", "913"]
    assert grid.dtype == np.uint16 and grid.shape == mask.shape
    assert grid[0, :3].tolist() == [1, 0, 2]
    assert np.count_nonzero(grid) == 2


def test_compare_entire_mask_before_dropping_mixed_cell(monkeypatch, tmp_path):
    window, mask = _window()
    raster = _mock_interiors(monkeypatch, tmp_path)
    raster[1, 3] = 0
    with pytest.raises(ValueError, match="reproduisent"):
        fp.labels("33", 2024, window, mask)


def test_wrong_grid_and_source_rejected(monkeypatch, tmp_path):
    window, mask = _window()
    _mock_interiors(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match="Grille"):
        fp.labels("33", 2024, window | dict(transform=[20, 0, 0, 0, -20, 0]), mask)
    with pytest.raises(ValueError, match="millésime"):
        fp.labels("33", 2023, window, mask)
    with pytest.raises(ValueError, match="Masque"):
        fp.labels("33", 2024, window, np.roll(mask, 2, axis=1))
    monkeypatch.setattr(fp, "_sources", lambda: {"masks/33-2022-0": {}})
    with pytest.raises(ValueError, match="incompatibles"):
        fp.labels("33", 2024, window, mask)


def _windows(z):
    for row in json.loads(z.read("observations.json")).values():
        for w in row["windows"]:
            if w["shots"]:
                packed = z.read(w["mask_key"])
                mask = np.unpackbits(np.frombuffer(packed, np.uint8)).reshape(fp.SHAPE).astype(bool)
                yield row["department"], row["year"], w, mask


def test_packaged_grids_match_all_observations_without_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(fp.vine_masks, "ROOT", tmp_path)
    monkeypatch.setattr(fp.parcel_collect, "ROOT", tmp_path)
    seen = set()
    cells = 0
    with ZipFile(fp.SNAPSHOT) as z, ZipFile(wine_calendar.SNAPSHOT) as calendar:
        for code, year, w, mask in _windows(calendar):
            labels, ids = fp.read(z, code, year, w, mask)
            assert ids[0] == ""
            assert len(ids) - 1 <= w["parcels"]
            assert np.array_equal(labels != 0, mask)
            cells += int(mask.sum())
            seen.add(w["mask_key"])
        assert seen == set(json.loads(z.read("manifest.json"))["windows"])
    assert len(seen) == 187 and cells == 328332


@pytest.mark.parametrize("suffix", [".json", ".u16"])
def test_changes_to_ids_or_labels_are_rejected(suffix):
    with ZipFile(wine_calendar.SNAPSHOT) as calendar:
        code, year, w, mask = next(_windows(calendar))
    stream = io.BytesIO()
    key = w["mask_key"]
    with ZipFile(fp.SNAPSHOT) as src, ZipFile(stream, "w") as out:
        for name in ("manifest.json", key + ".json", key + ".u16"):
            out.writestr(name, src.read(name) + (b" " if name == key + suffix else b""))
    with ZipFile(stream) as z, pytest.raises(ValueError, match="modifié"):
        fp.read(z, code, year, w, mask)
