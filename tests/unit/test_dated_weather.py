"""Reproduce the weather cutoff and coverage rules without a network or local cache."""

import gzip
import hashlib
from io import BytesIO

import pytest

from orbitrisk.catalog import dated_weather as weather


def _raw(*lines):
    return gzip.compress(("numer_sta;date;t\n" + "\n".join(lines)).encode())


def test_three_hourly_kelvin_readings_are_never_imputed():
    values = ["273.15", "272.15", "mq", "", "NaN", "inf", "0", "9999", "bad"]
    raw = _raw(
        *(
            f"07005;202305{slot}0000;{value}"
            for slot, value in zip(sorted(weather.SCHEDULE), values, strict=False)
        )
    )
    samples = weather._series(raw, 2023)["07005"]
    assert list(samples.values()) == [0, -1, *([None] * 7)]
    row = weather._summary(samples)
    assert row["valid"] == 2 and len(row["invalid"]) == 7 and len(row["missing"]) == 239
    assert row["temp_c"] is row["min_c"] is row["max_c"] is None


@pytest.mark.parametrize(
    "stamp",
    ["20230501000000", "20220501030000", "20230601000000", "20230501010000", "20230501031000"],
)
def test_duplicate_or_off_schedule_readings_are_rejected(stamp):
    raw = _raw("07005;20230501000000;282", f"07005;{stamp};280")
    with pytest.raises(ValueError, match="Créneau SYNOP"):
        weather._series(raw, 2023)


def test_coverage_includes_each_day_and_time_of_day():
    series = {k: 12 for k in weather.SCHEDULE}
    series["0112"] = 20
    series["0200"] = None
    result = weather._summary(series)
    assert result["temp_c"] == round(12 + 8 / 247, 6)
    assert result["min_c"] == 12 and result["max_c"] == 20
    assert result["missing"] == [] and result["invalid"] == ["0200"]
    # High total coverage can still hide a whole day or repeated missing afternoons.
    for bad in [{"0112", "0115", "0118", "0121", "0100"}, {f"{d:02}15" for d in range(1, 8)}]:
        partial = weather._summary({k: v for k, v in series.items() if k not in bad})
        assert partial["coverage_pct"] > 95 and partial["temp_c"] is None
    assert weather._summary({})["status"] == "missing"


def test_station_choice_is_fixed_even_when_a_new_one_is_closer(monkeypatch):
    a = _raw("07005;20180501000000;270", "07149;20180501000000;290")
    b = _raw("07149;20230501000000;291", "07099;20230501000000;300")
    monkeypatch.setattr(weather, "_read", lambda year: (a if year == 2018 else b, {}))
    monkeypatch.setattr(weather, "YEARS", (2018, 2023))
    monkeypatch.setattr(weather, "STATIONS", {k: weather.STATIONS[k] for k in ["07005", "07149"]})
    monkeypatch.setattr(weather, "SITES", {"80": ("Le Hamel", 2.56, 49.88)})
    data = weather.observations()
    assert data["80-2018"]["station"] == data["80-2023"]["station"] == "07005"
    assert data["80-2023"]["temp_c"] is None and data["80-2023"]["valid"] == 0
    assert data["80-2018"]["distance_km"] == data["80-2023"]["distance_km"]


def test_fetch_pins_the_edition_and_offline_mode_rechecks_bytes(monkeypatch, tmp_path):
    raw = b"frozen"
    monkeypatch.setattr(weather, "ROOT", tmp_path)
    monkeypatch.setitem(weather.EDITIONS, 2023, (18, hashlib.sha256(raw).hexdigest()))
    headers = {}

    def mock(*args, **kwargs):
        response = BytesIO(raw)
        response.headers = headers
        return response

    monkeypatch.setattr(weather, "urlopen", mock)
    for header in [None, "Thu, 01 Jun 2023 21:10:18 GMT"]:
        headers["Last-Modified"] = header
        with pytest.raises(ValueError, match="Édition SYNOP"):
            weather._read(2023, fetch=True)
    headers["Last-Modified"] = "Wed, 31 May 2023 21:10:18 GMT"
    _, meta = weather._read(2023, fetch=True)
    assert meta["available"] == "2023-05-31" and meta["observed_through"] < meta["modified"]
    monkeypatch.setattr(weather, "urlopen", lambda *a, **kw: pytest.fail("accès réseau"))
    assert weather._read(2023) == (raw, meta)
    (tmp_path / "synop.202305.csv.gz").write_bytes(b"edited")
    with pytest.raises(ValueError, match="Empreinte SYNOP"):
        weather._read(2023)
