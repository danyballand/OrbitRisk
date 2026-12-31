import hashlib
import io
import json
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlsplit

import pytest
from shapely.geometry import Polygon, box, mapping, shape

from orbitrisk.catalog import parcel_rpg as rpg

CENTRE = (1.55, 48.22)
SQUARE = box(592300, 6792000, 592375, 6792100)


@pytest.fixture
def wfs(monkeypatch):
    rpg._layer_2025.cache_clear()
    request = Mock()
    monkeypatch.setattr(rpg, "urlopen", request)
    yield request
    rpg._layer_2025.cache_clear()


def feature(key, code="BTH", group="1", geometry=SQUARE, latest=False):
    props = dict(code_cultu=code, code_group=group)
    props["num_parcel" if latest else "id_parcel"] = key
    return dict(type="Feature", properties=props, geometry=mapping(geometry))


def page(*features, total=None, **changes):
    count = len(features) if total is None else total
    data = dict(
        type="FeatureCollection",
        features=features,
        crs=dict(properties=dict(name="urn:ogc:def:crs:EPSG::2154")),
        numberMatched=count,
        numberReturned=len(features),
        totalFeatures=count,
    )
    return json.dumps(data | changes).encode()


def params(wfs, index):
    return dict(parse_qsl(urlsplit(wfs.call_args_list[index].args[0]).query))


def test_native_extent_crop_families_paging_and_exact_provenance(wfs):
    first = page(
        feature("1"),
        feature("2", "BTP", "01"),
        feature("3", "BDH", "4"),
        feature("4", "MID", "2"),
        feature("5", "VRN", "21"),
        total=9,
    )
    second = page(
        feature("6", "VRC", "21"),
        feature("7", "MIS", "2"),
        feature("8", "CAR", "25"),
        feature("9", "PTC", "25"),
        total=9,
    )
    wfs.side_effect = [io.BytesIO(first), io.BytesIO(second)]
    result = rpg.fetch(*CENTRE, 2018)
    a, b = params(wfs, 0), params(wfs, 1)
    assert a["BBOX"] == "590265,6790011,594365,6794111,EPSG:2154"
    assert a["SRSNAME"] == "EPSG:2154" and a["TYPENAMES"] == "RPG.2018:parcelles_graphiques"
    assert a["SORTBY"] == "id_parcel" and a["STARTINDEX"] == "0"
    assert b == a | {"STARTINDEX": "5"}
    assert {r["code"]: r["crop"] for r in result["parcels"]} == {
        "BTH": "wheat",
        "BTP": "wheat",
        "VRC": "wine",
        "MIS": "maize",
        "CAR": "carrot",
        "PTC": "potato",
    }
    assert shape(result["parcels"][0]["geometry"]).equals(SQUARE)
    source = result["source"]
    assert source["matched"] == 9 and source["selected"] == 6 and source["published"] is None
    assert source["sha256"] == hashlib.sha256(first + second).hexdigest()
    assert source["requests"][1]["sha256"] == hashlib.sha256(second).hexdigest()
    json.dumps(result, allow_nan=False)


def capabilities(latest, explicit=False):
    def layer(name, year):
        return (
            f"<FeatureType><Name>RPG.{name}:parcelles_graphiques</Name>"
            f"<Title>Registre parcellaire graphique (RPG) {year} : Parcelles graphiques</Title>"
            "</FeatureType>"
        )

    body = layer("LATEST", latest)
    if explicit:
        body += layer("2025", 2025)
    return f'<WFS_Capabilities xmlns="http://www.opengis.net/wfs/2.0">{body}</WFS_Capabilities>'.encode()


@pytest.mark.parametrize("explicit", [True, False])
def test_2025_prefers_a_named_layer_and_checks_the_alias_once(wfs, explicit):
    xml = capabilities(2025, explicit)
    raw = page(feature("42", latest=True))
    wfs.side_effect = [io.BytesIO(content) for content in [xml, raw, raw]]
    a = rpg.fetch(*CENTRE, 2025)
    assert a == rpg.fetch(*CENTRE, 2025)
    assert a["parcels"][0]["id"] == "42"
    assert a["source"]["capabilities_sha256"] == hashlib.sha256(xml).hexdigest()
    assert wfs.call_count == 3 and params(wfs, 0)["REQUEST"] == "GetCapabilities"
    assert params(wfs, 1)["SORTBY"] == "num_parcel"
    version = "2025" if explicit else "LATEST"
    assert params(wfs, 1)["TYPENAMES"] == f"RPG.{version}:parcelles_graphiques"


def test_refuse_latest_alias_after_rollover(wfs):
    wfs.return_value = io.BytesIO(capabilities(2026))
    with pytest.raises(ValueError, match="2025"):
        rpg.fetch(*CENTRE, 2025)
    assert wfs.call_count == 1


@pytest.mark.parametrize(
    "pages",
    [
        [page(feature("1"), crs={"properties": {"name": "EPSG:4326"}})],
        [page(feature("1"), numberReturned=2)],
        [page(feature("1"), total=2), page(total=2)],
        [page(feature("1"), total=2), page(feature("1"), total=2)],
        [page(feature("1"), total=2), page(feature("2"), total=3)],
        [page(feature("1"), total=100_000)],
        [page(feature("1", group="21"))],
        [page(feature("1", latest=True))],
        [b"<ExceptionReport/>"],
    ],
)
def test_malformed_shifted_or_truncated_response_cannot_be_a_partial_success(wfs, pages):
    wfs.side_effect = [io.BytesIO(p) for p in pages]
    with pytest.raises(ValueError):
        rpg.fetch(*CENTRE, 2024)


def test_repair_crossed_polygon_keep_only_intersections_and_accept_empty_windows(wfs):
    bow = Polygon([(592300, 6792000), (592400, 6792100), (592300, 6792100), (592400, 6792000)])
    raw = page(
        feature("1", geometry=bow), feature("2", geometry=box(500000, 6000000, 500010, 6000010))
    )
    wfs.side_effect = [io.BytesIO(raw), io.BytesIO(page())]
    [parcel] = rpg.fetch(*CENTRE, 2023)["parcels"]
    geom = shape(parcel["geometry"])
    assert geom.is_valid and geom.area == 5000
    assert not rpg.fetch(*CENTRE, 2024)["parcels"]


def test_input_limits_response_budget_and_rate_limit_propagation(wfs, monkeypatch):
    for args in ((*CENTRE, 2017), (*CENTRE, 2026), (-79, 43, 2024), (1.2, float("nan"), 2024)):
        with pytest.raises(ValueError):
            rpg.fetch(*args)
    assert not wfs.called
    monkeypatch.setattr(rpg, "MAX_BYTES", 10)
    wfs.return_value = io.BytesIO(page())
    with pytest.raises(ValueError, match="volumineuse"):
        rpg.fetch(*CENTRE, 2024)
    wfs.side_effect = HTTPError(rpg.WFS, 429, "Quota", {}, None)
    with pytest.raises(HTTPError) as error:
        rpg.fetch(*CENTRE, 2024)
    assert error.value.code == 429
