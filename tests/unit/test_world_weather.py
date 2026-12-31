import gzip
import hashlib
import io
import json
from datetime import date, timedelta
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from orbitrisk.catalog import world_weather as power

POINT = (35.6677, 138.5751, 2019, 2020)


@pytest.fixture
def payload(monkeypatch, tmp_path):
    days = [(date(2019, 1, 1) + timedelta(days=n)).strftime("%Y%m%d") for n in range(731)]
    base = dict(T2M=10, T2M_MAX=29.99, PRECTOTCORR=0.1, GWETROOT=0.5)
    series = {key: dict.fromkeys(days, value) for key, value in base.items()}
    series["T2M"]["20200229"] = 20
    series["T2M_MAX"]["20200229"] = 30
    series["GWETROOT"]["20200229"] = 1
    data = dict(
        header=dict(
            time_standard="UTC",
            sources=["MERRA2", "POWER"],
            start="20190101",
            end="20201231",
            fill_value=-999,
        ),
        geometry=dict(coordinates=[138.575, 35.668, 732.27]),
        parameters={key: dict(units=unit) for key, unit in power.UNITS.items()},
        properties=dict(parameter=series),
    )
    monkeypatch.setattr(power, "ROOT", tmp_path)
    monkeypatch.setattr(power, "_next_request", 0.0)
    monkeypatch.setattr(power, "urlopen", lambda *a, **kw: io.BytesIO(json.dumps(data).encode()))
    return data


def test_full_utc_calendars_and_source_integrity(payload, monkeypatch, tmp_path):
    report = power.weather(*POINT, lambda msg: None)
    assert report["sha256"] == hashlib.sha256(json.dumps(payload).encode()).hexdigest()
    query = parse_qs(urlsplit(report["url"]).query)
    assert query["time-standard"] == ["UTC"]
    assert query["latitude"] == ["35.6677"]
    assert query["start"] == ["20190101"] and query["end"] == ["20201231"]
    assert len(report["monthly"]) == 24
    assert report["monthly"][13] == dict(
        year=2020,
        month=2,
        temp=pytest.approx(10 + 10 / 29),
        rain=2.9,
        hot=1,
        soil=pytest.approx(0.5 + 0.5 / 29),
    )
    assert report["annual"] == [
        dict(year=2019, temp=10, rain=36.5, hot=0, soil=0.5),
        dict(
            year=2020,
            temp=pytest.approx(10 + 10 / 366),
            rain=36.6,
            hot=1,
            soil=pytest.approx(0.5 + 0.5 / 366),
        ),
    ]
    monkeypatch.setattr(power, "urlopen", lambda *a, **kw: pytest.fail("unexpected download"))
    assert power.weather(*POINT, lambda msg: None) == report
    (cached,) = tmp_path.iterdir()
    cached.write_bytes(gzip.compress(b"{}"))
    with pytest.raises(ValueError, match="Empreinte"):
        power.weather(*POINT, lambda msg: None)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["properties"]["parameter"]["T2M"].pop("20200229"),
        lambda d: d["properties"]["parameter"]["T2M_MAX"].update({"20190101": None}),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].update({"20190101": -0.1}),
        lambda d: d["properties"]["parameter"]["GWETROOT"].update({"20190101": -999}),
        lambda d: d["properties"]["parameter"]["GWETROOT"].update({"20190101": 1.5}),
        lambda d: d["properties"]["parameter"]["T2M"].update({"20190101": float("nan")}),
        lambda d: d["parameters"]["T2M"].update(units="K"),
        lambda d: d["header"].update(time_standard="LST"),
        lambda d: d["geometry"].update(coordinates=[0, 0]),
    ],
)
def test_unavailable_or_inconsistent_series_never_cached(payload, tmp_path, change):
    change(payload)
    with pytest.raises(ValueError, match="NASA POWER"):
        power.weather(*POINT, lambda msg: None)
    assert not list(tmp_path.iterdir())


def test_invalid_selections_cancellation_and_remote_limit(monkeypatch, tmp_path, payload):
    def limited(url, timeout):
        raise HTTPError(url, 429, "Rate limited", {}, None)

    monkeypatch.setattr(power, "urlopen", limited)
    for args in [(91, 0, 2000, 2020), (0, 0, 1980, 2000), (0, 0, 2002, 2001), (0, 0, 2025, 2026)]:
        with pytest.raises(ValueError):
            power.weather(*args, lambda msg: None)
    clock = SimpleNamespace(monotonic=lambda: 0.0, sleep=lambda _: pytest.fail("unexpected wait"))
    monkeypatch.setattr(power, "time", clock)
    with pytest.raises(HTTPError) as error:
        power.weather(*POINT, lambda msg: None)
    assert error.value.code == 429

    def cancel(message):
        if "Pause" in message:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        power.weather(*POINT, cancel)
    assert not list(tmp_path.iterdir())
