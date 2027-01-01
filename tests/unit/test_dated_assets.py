"""Edition checks for Sentinel-2 scenes shared by independent windows."""

import json
import sys
from unittest.mock import MagicMock

import pytest

from orbitrisk.catalog import dated_assets as dates


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.setattr(dates, "ROOT", tmp_path)
    key = "S2A_31UCP_20250516_0_L2A"
    urls = {b: f"{dates.BASE}31/U/CP/2025/5/{key}/{code}.tif" for b, code in dates.BANDS.items()}
    item = {
        "id": key,
        "collection": "sentinel-2-l2a",
        "properties": {
            "datetime": "2025-05-16T10:57:47Z",
            "created": "2025-05-16T17:13:59.124Z",
            "updated": "2025-05-19T13:13:59Z",
            "eo:cloud_cover": 3,
            "s2:processing_baseline": "05.11",
            "earthsearch:boa_offset_applied": True,
        },
        "assets": {
            b: {"href": url, "raster:bands": [{"scale": 0.0001}]} for b, url in urls.items()
        },
    }
    record = dict(
        schema=1,
        scene_id=key,
        assets={
            b: dict(
                url=url,
                etag='"1234-2"',
                content_length=100,
                last_modified="Fri, 16 May 2025 16:00:00 GMT",
            )
            for b, url in urls.items()
        },
    )
    return item, record, tmp_path / f"{key}.json"


def test_utc_dates_come_from_both_publication_and_assets(sample):
    item, record, path = sample
    assert dates.evidence(item)["available"] is None
    path.write_text(json.dumps(record))
    assert dates.evidence(item)["available"] == "2025-05-19"
    item["properties"]["updated"] = "2025-06-30T22:30:01-03:00"
    assert dates.evidence(item)["available"] == "2025-07-01"
    for band in dates.BANDS:
        record["assets"][band]["last_modified"] = "Sat, 19 Jul 2025 00:01:00 GMT"
        path.write_text(json.dumps(record))
        evidence = dates.evidence(item)
        assert evidence["available"] == "2025-07-19"
        assert evidence["url"].endswith("/items/" + item["id"])
        assert evidence["assets"] == record["assets"]
        assert evidence["date"] == "2025-05-16"
        record["assets"][band]["last_modified"] = "Fri, 16 May 2025 16:00:00 GMT"


@pytest.mark.parametrize(
    "key", ["created", "updated", "content_length", "etag", "last_modified", "scl"]
)
def test_any_missing_version_metadata_disables_the_scene(sample, key):
    item, record, path = sample
    if key in item["properties"]:
        del item["properties"][key]
    elif key in record["assets"]:
        del record["assets"][key]
    else:
        del record["assets"]["nir"][key]
    path.write_text(json.dumps(record))
    assert dates.evidence(item)["available"] is None


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("created", "2025-05-16T12:00:10"),
        ("updated", "2025-05-16T16:30:00Z"),
        ("datetime", "2025-05-17T10:00:00Z"),
        ("last_modified", "Thu, 15 May 2025 15:06:00 GMT"),
        ("last_modified", "Fri, 16 May 2025 16:00:00"),
        ("url", "https://other.invalid/B04.tif"),
        ("etag", ""),
        ("content_length", 0),
        ("scene_id", "S2B_31UCP_20250516_1_L2A"),
        ("schema", 2),
        ("collection", "sentinel-2-c1-l2a"),
    ],
)
def test_reject_mismatched_metadata(sample, key, value):
    item, record, path = sample
    for target in [item, item["properties"], record, record["assets"]["red"]]:
        if key in target:
            target[key] = value
            break
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        dates.evidence(item)


def test_wrong_band_not_accepted_even_when_cached_url_matches_index(sample):
    item, record, path = sample
    wrong = item["assets"]["red"]["href"]
    item["assets"]["nir"]["href"] = record["assets"]["nir"]["url"] = wrong
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="URL"):
        dates.evidence(item)


def test_head_only_cache_resume_and_failed_refresh_preserves_complete_record(sample, monkeypatch):
    item, record, path = sample
    session = MagicMock()
    monkeypatch.setattr(dates, "HTTPSConnection", lambda *a, **kw: session)
    response = session.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.headers = {
        "ETag": '"1234-2"',
        "Last-Modified": "Fri, 16 May 2025 16:00:00 GMT",
        "Content-Length": "100",
    }
    dates.collect(item)
    assert json.loads(path.read_bytes()) == record
    dates.collect(item)
    assert [c.args for c in session.request.call_args_list] == [
        ("HEAD", f"/sentinel-s2-l2a-cogs/31/U/CP/2025/5/{item['id']}/{code}.tif")
        for code in dates.BANDS.values()
    ]
    response.status = 429
    with pytest.raises(OSError, match="429"):
        dates.collect(item, refresh=True)
    assert json.loads(path.read_bytes()) == record


def test_shared_tile_requires_identical_versions_in_every_local_index(
    sample, monkeypatch, tmp_path
):
    item, _, _ = sample
    monkeypatch.setattr(dates.season_collect, "ROOT", tmp_path)
    monkeypatch.setattr(
        dates.season_collect, "grids", lambda *, fields: {("28", 2025): {}, ("45", 2025): {}}
    )
    monkeypatch.setattr(dates.season_collect, "select", lambda items, y, g: {(5, 2): items[0]})
    for code in ("28", "45"):
        folder = tmp_path / f"{code}-2025"
        folder.mkdir()
        (folder / "index.json").write_text(json.dumps([item]))
    assert dates._scenes() == {item["id"]: item}
    item["properties"]["updated"] = "2026-01-01T10:00:00Z"
    (tmp_path / "45-2025/index.json").write_text(json.dumps([item]))
    with pytest.raises(ValueError, match="Versions différentes"):
        dates._scenes()


def _for_month(sample, month):
    item, record, path = sample
    raw = json.dumps([item, record])
    raw = raw.replace("20250516", f"2025{month:02d}16").replace("/2025/5/", f"/2025/{month}/")
    item, record = json.loads(raw.replace("2025-05-", f"2025-{month:02d}-"))
    return item, record, path.with_name(item["id"] + ".json")


@pytest.mark.parametrize("month", [3, 4])
def test_spring_slots_are_explicit_and_require_the_last_of_four_assets(sample, month):
    item, record, path = _for_month(sample, month)
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="mois"):
        dates.evidence(item)
    assert dates.evidence(item, month=month)["available"] == "2025-05-16"
    record["assets"]["scl"]["last_modified"] = "Tue, 01 Jul 2025 00:01:00 GMT"
    path.write_text(json.dumps(record))
    assert dates.evidence(item, month=month)["available"] == "2025-07-01"
    del record["assets"]["swir16"]
    path.write_text(json.dumps(record))
    assert dates.evidence(item, month=month)["available"] is None


def test_june_is_opt_in_and_still_requires_matching_asset_dates(sample):
    item, record, path = _for_month(sample, 6)
    with pytest.raises(ValueError, match="mois"):
        dates.evidence(item, month=5)
    with pytest.raises(ValueError, match="mois"):
        dates.evidence(sample[0], month=6)
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="antérieure"):
        dates.evidence(item, month=6)
    for asset in record["assets"].values():
        asset["last_modified"] = "Fri, 20 Jun 2025 16:00:00 GMT"
    path.write_text(json.dumps(record))
    assert dates.evidence(item, month=6)["available"] == "2025-06-20"


@pytest.mark.parametrize("month", [2, 7, 8, 5.0, True])
def test_evidence_rejects_months_outside_march_to_june_and_untyped_values(sample, month):
    item, _, _ = sample
    with pytest.raises(ValueError, match="mars"):
        dates.evidence(item, month=month)


def test_spring_cli_retains_may_default_and_deduplicates_before_head(sample, monkeypatch, tmp_path):
    items = [_for_month(sample, month)[0] for month in range(3, 7)]
    monkeypatch.setattr(dates.season_collect, "ROOT", tmp_path)
    monkeypatch.setattr(
        dates.season_collect, "grids", lambda *, fields: {("28", 2025): {}, ("45", 2025): {}}
    )
    monkeypatch.setattr(
        dates.season_collect,
        "select",
        lambda rows, y, g: {(m, 2): row for m, row in enumerate(rows, start=3)},
    )
    for code in ("28", "45"):
        folder = tmp_path / f"{code}-2025"
        folder.mkdir()
        (folder / "index.json").write_text(json.dumps(items))

    calls = []

    def collect(item, *, month, refresh):
        calls.append((item["id"], month, refresh))

    monkeypatch.setattr(dates, "collect", collect)
    monkeypatch.setattr(sys, "argv", ["dated_assets"])
    dates.main()
    assert calls == [(items[2]["id"], 5, False)]
    calls.clear()
    monkeypatch.setattr(sys, "argv", ["dated_assets", "--spring", "--refresh"])
    dates.main()
    assert sorted(calls) == [(item["id"], m, True) for m, item in enumerate(items[:3], start=3)]
