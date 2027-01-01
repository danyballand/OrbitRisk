"""Offline checks for spring weather windows, coverage and publication dates."""

import gzip
import hashlib
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest

from orbitrisk.catalog import spring_weather as w

START = datetime(2023, 3, 1, tzinfo=UTC)


def _records():
    return {START + i * w.STEP: {"t": "273.15", "rr3": "1.0"} for i in range(92 * 8)}


def _aggregate(records):
    return w._season([w._month(records, 2023, m) | {"available": "2023-05-31"} for m in w.MONTHS])


def test_month_boundary_totals_are_assigned_once_and_do_not_spill_past_may():
    records = _records()
    records[START]["rr3"] = "1000"
    records[datetime(2023, 4, 1, tzinfo=UTC)]["rr3"] = "2"
    records[datetime(2023, 5, 1, tzinfo=UTC)]["rr3"] = "3"
    records[datetime(2023, 6, 1, tzinfo=UTC)] = {"rr3": "1000", "t": "315"}
    spring = _aggregate(records)
    assert [m["rain_slots"] for m in spring["months"]] == [248, 240, 247]
    assert [m["rain_mm"] for m in spring["months"]] == [249, 242, 247]
    assert spring["rain_mm"] == 738 and spring["rain_complete"]
    assert spring["rain_through"] == "2023-05-31T21:00:00+00:00"
    assert spring["hot_days"] == spring["frost_days"] == 0


def test_prefer_three_hour_windows_and_recover_missing_interval_without_double_counting():
    # Report at 09 UTC can cover the gap at 06. The two 6 h reports overlap.
    series = {
        START + w.STEP: {"rr3": "1", "rr6": "300"},
        START + 2 * w.STEP: {"rr3": "mq", "rr6": "3"},
        START + 3 * w.STEP: {"rr3": "4", "rr6": "6"},
        START + 4 * w.STEP: {"rr3": "8", "rr12": "900"},
    }
    r = w._rain(series, START, 4)
    assert r["rain_mm"] == 15 and r["rain_complete"] and r["rain_valid"] == 4
    assert list(r["rain_longer_hours"].values()) == [6]
    series[START + 2 * w.STEP]["rr3"] = "2"
    series[START + 2 * w.STEP]["rr6"] = "25"
    series[START + 3 * w.STEP]["rr6"] = "26"
    r = w._rain(series, START, 4)
    assert r["rain_mm"] == 15 and not r["rain_longer_hours"]


@pytest.mark.parametrize("bad", ["mq", "-0.2", "NaN", "inf", "", None])
def test_gaps_and_traces_are_audited_and_not_scaled_or_converted_to_dry_weather(bad):
    series = _records()
    series[START + w.STEP]["rr3"] = bad
    series[START + 2 * w.STEP]["rr3"] = "-0.100000"
    measured = w._rain(series, START, 50)
    assert measured["rain_mm"] == 48 and measured["rain_coverage_pct"] == 98
    assert measured["rain_traces"] == 1 and not measured["rain_complete"]
    assert measured["rain_gaps"] == ["2023-03-01T03:00:00+00:00"]
    assert w._rain(series, START, 49)["rain_mm"] is None
    del series[START + 3 * w.STEP]
    assert w._rain(series, START, 50)["rain_mm"] is None


def test_hot_days_do_not_duplicate_and_spells_cross_months():
    series = _records()
    for day in [0, 1, 29, 30, 31, 32]:
        for hour in (12, 15):
            series[START + timedelta(days=day, hours=hour)]["t"] = "298.15"
    series[START]["t"] = "273.05"
    series[START + w.STEP]["t"] = "200"
    series[START + 9 * w.STEP]["t"] = "273.15"
    series[START + 8 * 2 * w.STEP]["t"] = "298.05"
    row = _aggregate(series)
    assert row["frost_days"] == 1 and row["hot_days"] == 6 and row["hot_spell"] == 4
    assert [m["hot_spell"] for m in row["months"]] == [2, 2, 0]
    assert row["months"][0]["temp_gaps"] == [(START + w.STEP).isoformat()]


def test_monthly_quality_controls_are_separate_and_apply_before_aggregation():
    series = _records()
    for n in range(5):
        series[START + n * w.STEP]["t"] = "mq"
    row = _aggregate(series)
    assert row["hot_days"] is row["frost_days"] is row["hot_spell"] is row["temp_c"] is None
    assert row["rain_complete"] and row["rain_mm"] == 735
    series = _records()
    for n in range(1, 6):
        series[START + n * w.STEP]["rr3"] = "mq"
    row = _aggregate(series)
    assert row["rain_coverage_pct"] > 99 and row["rain_mm"] is None
    assert row["temp_c"] == 0 and row["hot_days"] == 0
    with pytest.raises(ValueError):
        w._season(row["months"][::-1])


@pytest.mark.parametrize(
    "stamp", ["20230301000000", "20230301040000", "20230401000000", "20220301030000"]
)
def test_off_schedule_readings_and_duplicates_are_rejected(stamp):
    raw = gzip.compress(
        ("numer_sta;date;t;rr3\n07005;20230301000000;282;5\n07005;" + stamp + ";275;2").encode()
    )
    with pytest.raises(ValueError, match="Créneau SYNOP"):
        w._parse(raw, 2023, 3, {"07005": {}})


def test_archive_download_checks_timestamp_and_digest_without_replacing_existing_cache(
    monkeypatch, tmp_path
):
    raw = b"known"
    monkeypatch.setattr(w.may, "ROOT", tmp_path)
    monkeypatch.setitem(w.EDITIONS, (2023, 3), (15, hashlib.sha256(raw).hexdigest()))
    headers = {}

    def request(*args, **kwargs):
        response = BytesIO(raw)
        response.headers = headers
        return response

    monkeypatch.setattr(w, "urlopen", request)
    for stamp in (None, "Mon, 03 Apr 2023 21:10:15 GMT"):
        headers["Last-Modified"] = stamp
        with pytest.raises(ValueError, match="Édition SYNOP"):
            w._read(2023, 3, fetch=True)
    headers["Last-Modified"] = "Fri, 31 Mar 2023 21:10:15 GMT"
    _, info = w._read(2023, 3, fetch=True)
    assert info["available"] == "2023-03-31"
    monkeypatch.setattr(w, "urlopen", lambda *a, **kw: pytest.fail("Unexpected network request"))
    assert w._read(2023, 3) == (raw, info)
    path = tmp_path / "synop.202303.csv.gz"
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="Empreinte"):
        w._read(2023, 3, fetch=True)
    assert path.read_bytes() == b"modified"


def test_monthly_availability_includes_closing_report_and_station_version(monkeypatch):
    station = dict(
        station="07149",
        station_name="Orly",
        station_available="2020-12-05",
        temp_c=0.0,
        distance_km=10.0,
        lat=49,
        lon=2,
        station_url="station",
    )
    monkeypatch.setattr(w, "YEARS", (2023,))
    monkeypatch.setattr(w, "SITES", {"28": ("Villars", 1.55, 48.22)})
    monkeypatch.setattr(w.may, "observations", lambda: {"28-2023": station})
    series = _records()

    def read(year, month):
        assert year == 2023 and month in (3, 4, 5)
        header = "numer_sta;date;t;rr3\n"
        rows = "".join(
            f"07149;{stamp:%Y%m%d%H%M%S};273.15;1\n" for stamp in series if stamp.month == month
        )
        return gzip.compress((header + rows).encode()), {"available": f"2023-0{month + 1}-03"}

    monkeypatch.setattr(w, "_read", read)
    row = w.observations()["28-2023"]
    assert row["available"] == "2023-06-03"
    assert [m["available"] for m in row["months"]] == ["2023-05-03", "2023-06-03", "2023-06-03"]
    station["station_available"] = "2025-03-01"
    assert w.observations()["28-2023"]["available"] == "2025-03-01"
