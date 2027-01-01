"""Station coverage, dated archives and the two historical months with duplicate reports."""

import gzip
import hashlib
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest

from orbitrisk.catalog import coverage_weather as w

HEADER = "numer_sta;date;t;rr3;rr6;rr12;rr24\n"


def _file(*rows):
    return gzip.compress((HEADER + "\n".join(rows)).encode())


def test_legacy_editions_include_republished_archives_without_relabeling_them():
    assert set(w.EDITIONS) == {(y, m) for y in range(2014, 2018) for m in w.spring.MONTHS}
    assert [w.EDITIONS[2014, m][0][:10] for m in w.spring.MONTHS] == ["2015-03-03"] * 3
    assert [w.EDITIONS[2015, m][0][:10] for m in w.spring.MONTHS] == ["2015-11-12"] * 3
    assert set(w.YEARS) == set(range(2014, 2026))
    assert len(w.may.STATIONS) == 42


def test_download_requires_exact_version_and_never_replaces_corrupt_cache(monkeypatch, tmp_path):
    raw = b"frozen"
    monkeypatch.setattr(w.may, "ROOT", tmp_path)
    monkeypatch.setitem(
        w.EDITIONS, (2014, 3), ("2015-03-03T13:34:28+00:00", hashlib.sha256(raw).hexdigest())
    )
    headers = {}
    content = raw

    def request(url, timeout):
        assert url == w.may.ARCHIVE + "synop.201403.csv.gz"
        response = BytesIO(content)
        response.headers = headers
        return response

    monkeypatch.setattr(w, "urlopen", request)
    for stamp in (None, "Mon, 31 Mar 2014 21:10:15 GMT"):
        headers["Last-Modified"] = stamp
        with pytest.raises(ValueError, match="Édition SYNOP"):
            w._read(2014, 3, fetch=True)
    headers["Last-Modified"] = "Tue, 03 Mar 2015 13:34:28 GMT"
    content = b"altered"
    with pytest.raises(ValueError, match="Empreinte"):
        w._read(2014, 3, fetch=True)
    assert not list(tmp_path.iterdir())
    content = raw
    _, source = w._read(2014, 3, fetch=True)
    assert source["available"] == "2015-03-03"
    assert source["observed_through"] == "2014-03-31T21:00:00+00:00"
    monkeypatch.setattr(w, "urlopen", lambda *a, **kw: pytest.fail("Unexpected network request"))
    assert w._read(2014, 3) == (raw, source)
    path = tmp_path / "synop.201403.csv.gz"
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Empreinte"):
        w._read(2014, 3, fetch=True)
    assert path.read_bytes() == b"corrupt"


def test_repeated_values_are_used_once_and_conflicts_are_discarded_regardless_of_order():
    a = "07510;20150329060000;284.25;0.2;1.4;2.6;3.4"
    b = "07510;20150329060000;284.25;0.2;mq;3.0;3.4"
    c = "07510;20150329090000;285;0.1;mq;mq;mq"
    for first, second in [(a, b), (b, a)]:
        raw, audit = w._deduplicate(_file(first, c, second, c))
        series = {"07510": {}}
        w.spring._parse(raw, 2015, 3, series)
        assert audit == {"07510": {"20150329060000": ["rr6", "rr12"], "20150329090000": []}}
        assert len(series["07510"]) == 2
        report = series["07510"][datetime(2015, 3, 29, 6, tzinfo=UTC)]
        assert report["t"] == "284.25" and report["rr3"] == "0.2"
        assert report["rr6"] == report["rr12"] == "mq" and report["rr24"] == "3.4"
        assert (
            w.spring._rain(series["07510"], datetime(2015, 3, 29, 3, tzinfo=UTC), 2)["rain_mm"]
            == 0.3
        )


def test_deduplication_does_not_hide_out_of_schedule_records():
    record = "07280;20160506130000;290;0;0;mq;mq"
    raw, _ = w._deduplicate(_file(record, record))
    with pytest.raises(ValueError, match="Créneau SYNOP"):
        w.spring._parse(raw, 2016, 5, {"07280": {}})


def test_all_stations_are_retained_without_borrowing_reports(monkeypatch):
    roster = {"07510": ("Bordeaux", -0.68, 44.83), "07280": ("Dijon", 5.08, 47.26)}
    monkeypatch.setattr(w.may, "STATIONS", roster)
    monkeypatch.setattr(w, "YEARS", (2015,))
    start = datetime(2015, 3, 1, tzinfo=UTC)
    stamps = [start + timedelta(hours=3 * i) for i in range(92 * 8)]

    def read(year, month):
        assert year == 2015
        rows = [f"07510;{d:%Y%m%d%H%M%S};273.15;1;mq;mq;mq" for d in stamps if d.month == month]
        if month == 3:
            rows.append(rows[1])
        return _file(*rows), dict(available="2022-07-01" if month == 4 else "2015-11-12")

    monkeypatch.setattr(w, "_read", read)
    data = w.observations()
    assert set(data) == {"07510-2015", "07280-2015"}
    active = data["07510-2015"]
    assert active["rain_mm"] == 735 and active["temp_c"] == 0
    assert active["available"] == "2022-07-01"
    assert [m["available"] for m in active["months"]] == ["2022-07-01", "2022-07-01", "2020-12-05"]
    assert active["months"][0]["duplicates_dropped_fields"] == {"20150301030000": []}
    absent = data["07280-2015"]
    assert absent["station"] == "07280" and absent["station_name"] == "Dijon"
    assert absent["rain_mm"] is absent["temp_c"] is None
    assert absent["status"] == "insufficient"
