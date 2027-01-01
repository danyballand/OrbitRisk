import gzip
import json
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import numpy as np
import pytest
from shapely.geometry import box, mapping

from orbitrisk.catalog import fields, parcel_rpg, vine_masks


def test_central_mask_matches_each_annual_vine_layer():
    pilot = fields.report("wine")
    with ZipFile(fields.SNAPSHOT) as z:
        for site in pilot["sites"]:
            for campaign in site["seasons"]:
                year = campaign["year"]
                if year not in vine_masks.YEARS:
                    continue
                mask, count, source = vine_masks.read(site["code"], year, 0)
                assert np.array_equal(mask, fields._mask(z, campaign))
                assert count == campaign["parcels"]
                assert source["year"] == year and source["published"] is None
                assert campaign["rpg_url"] == source["url"]
    mask, count, _ = vine_masks.read("28", 2020, 0)
    assert not mask.any() and count == 0


def test_count_at_10m_and_mask_at_20m_do_not_conflate_partial_cells():
    grid = dict(crs=2154, transform=[10, 0, 0, 0, -10, 2560])

    def parcel(key, bounds, crop="wine"):
        return dict(
            id=key,
            code="VRC" if crop == "wine" else "BTH",
            crop=crop,
            geometry=mapping(box(*bounds)),
        )

    # Erosion leaves four centres in the first parcel and one in the second.
    parcels = [parcel("a", (10, 10, 50, 50)), parcel("b", (70, 10, 100, 40))]
    mask, count = vine_masks._interiors(parcels, grid)
    assert mask.dtype == np.bool_ and mask.shape == (128, 128)
    assert count == 2 and mask.sum() == 1 and mask[-2, 1]
    # An ambiguous centre must exclude the entire 20 m cell, in either order.
    parcels.append(parcel("c", (10, 10, 40, 40), "wheat"))
    for order in parcels, parcels[::-1]:
        mask, count = vine_masks._interiors(order, grid)
        assert count == 2 and not mask.any()


@pytest.mark.parametrize("year,pos", [(2016, 0), (2017, 1), (2023, 2)])
def test_empty_cache_entry_is_distinct_from_missing_or_relabelled_data(
    tmp_path, monkeypatch, year, pos
):
    monkeypatch.setattr(vine_masks, "ROOT", tmp_path)
    monkeypatch.setattr(vine_masks, "sleep", lambda delay: None)
    requests = []

    def page(url, limit):
        requests.append(parse_qs(urlsplit(url).query))
        return json.dumps(
            dict(
                type="FeatureCollection",
                features=[],
                numberMatched=0,
                numberReturned=0,
                crs=dict(properties=dict(name="urn:ogc:def:crs:EPSG::2154")),
            )
        ).encode()

    monkeypatch.setattr(parcel_rpg, "_read", page)
    with pytest.raises(FileNotFoundError):
        vine_masks.read("33", year, pos)
    for _ in range(2):
        vine_masks._collect("33", year, pos)
        mask, count, source = vine_masks.read("33", year, pos)
        assert not mask.any() and count == 0
        assert source["published"] is None and source["year"] == year
        assert "parcels" not in source
    assert len(requests) == 1
    assert requests[0]["TYPENAMES"] == [f"RPG.{year}:parcelles_graphiques"]
    path = next(tmp_path.iterdir())
    payload = json.loads(gzip.decompress(path.read_bytes()))
    payload["grid"]["transform"][2] += 20
    path.write_bytes(gzip.compress(json.dumps(payload).encode()))
    with pytest.raises(ValueError, match="Grille"):
        vine_masks.read("33", year, pos)
    payload["grid"]["transform"][2] -= 20
    payload["source"]["year"] += 1
    path.write_bytes(gzip.compress(json.dumps(payload).encode()))
    with pytest.raises(ValueError, match="Source"):
        vine_masks.read("33", year, pos)


def test_lagged_layers_are_opt_in_and_limited_to_valid_years():
    with pytest.raises(ValueError):
        parcel_rpg.fetch(2, 48, 2017)
    with pytest.raises(ValueError):
        parcel_rpg.fetch(2, 48, 2015, include_early=True)
    for args in [
        ("33", 2015, 0),
        ("33", 2024, 1),
        ("33", 2018, -1),
        ("33", 2018, True),
        ("../", 2018, 0),
    ]:
        with pytest.raises(ValueError):
            vine_masks.read(*args)
