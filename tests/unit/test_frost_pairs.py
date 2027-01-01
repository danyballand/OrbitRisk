"""Pair selection and pixel comparisons independent of the test harvest."""

from base64 import b64decode
from datetime import date

import numpy as np
import pytest

from orbitrisk.timeseries import frost_backtest as fb
from orbitrisk.timeseries import frost_pairs as fp


def test_cross_month_and_disjoint_episodes():
    assert fp.episodes(["2021-03-31", "2021-04-01", "2021-04-03"], 2021) == [
        dict(start="2021-03-31", end="2021-04-01", days=2),
        dict(start="2021-04-03", end="2021-04-03", days=1),
    ]
    assert not fp.episodes([], 2021)


@pytest.mark.parametrize(
    "days",
    [
        ["2021-03-01"] * 2,
        ["2021-03-02", "2021-03-01"],
        ["2021-02-28"],
        ["2021-07-01"],
        ["2020-06-01"],
    ],
)
def test_bad_frost_days(days):
    with pytest.raises(ValueError):
        fp.episodes(days, 2021)


def _shot(key, day, issued="2021-05-01"):
    return dict(key=key, date=day, available=issued, scene_id=key)


def _grid(n, value):
    a = np.full((2, 128, 128), 255, dtype=np.uint8)
    a.reshape(2, -1)[:, :n] = value
    return a


def test_strict_bracketing_and_selection_uses_edition_before_proximity():
    event = fp.episodes(["2021-04-01", "2021-04-02"], 2021)[0]
    shots = [
        _shot("a", "2021-03-11"),
        _shot("b", "2021-03-31", "2021-08-01"),
        _shot("c", "2021-04-02"),
        _shot("d", "2021-04-23"),
        _shot("e", "2021-04-24"),
    ]
    grids = {s["key"]: _grid(25, 160) for s in shots}
    group = fp.candidates(event, shots[::-1], grids, 25)
    assert [(r["before"]["key"], r["after"]["key"]) for r in group] == [("b", "d"), ("a", "d")]
    assert fp.select([group, group]) == [group[0]]
    assert fp.select([group], "2021-08-01") == [group[1]]
    assert not fp.select([group], "2021-05-01")
    grids["d"][:, 0, 0] = 254
    assert not fp.candidates(event, shots, grids, 25)


def test_same_pixels_and_signed_changes_for_parcels():
    a, b = _grid(50, 150), _grid(50, 145)
    a[:, 0, :8] = 254
    b[:, 0, 38:] = np.where(b[:, 0, 38:] == 255, 255, 254)
    labels = np.zeros((128, 128), dtype=np.uint16)
    labels[0, :20] = 1
    labels[0, 20:24] = 2
    labels[0, 24:50] = 3
    r = fp.measure(a, b, labels, ["", "01", "02", "03"], render=True)
    assert r["matched"] == 30 and r["coverage_pct"] == 60
    assert [p["id"] for p in r["parcels"]] == ["01"]
    assert r["ndvi"] == dict(before=0.5, after=0.45, delta=-0.05, declining_pct=100)
    for k in ("ndvi_before", "ndvi_after"):
        grid = b64decode(r["grid"][k])
        assert grid[0] == grid[40] == 254 and grid[50] == 255
    assert np.frombuffer(b64decode(r["grid"]["labels"]), dtype="<u2")[21] == 0
    b[:, 0, 37] = 254
    with pytest.raises(ValueError, match="Couverture"):
        fp.measure(a, b, labels, ["", "01", "02", "03"], render=True)


def test_control_rejects_missing_temperatures_other_frost_and_cloudy_intersection():
    pair = dict(before=dict(date="2021-04-04"), after=dict(date="2021-04-20"), pixels=25)
    event = (_grid(25, 150), _grid(25, 140))
    shots = [_shot("a", "2020-04-06"), _shot("b", "2020-04-24")]
    maps = {"a": _grid(25, 150), "b": _grid(25, 160)}
    month = dict(year=2020, month=4, frost_dates=[], frost_days=0)

    def control(m):
        return fp.reference(pair, 2020, [m], shots, maps, *event)

    assert control(month)["ndvi"] == dict(event=-0.1, reference=0.1, contrast=-0.2)
    assert control(month | dict(frost_days=None)) is None
    assert control(month | dict(frost_days=1, frost_dates=["2020-04-05"])) is None
    maps["b"][:, 0, 0] = 254
    assert control(month) is None


def test_late_images_do_not_replace_available_images_or_double_count_events():
    def pair(k, stamp, delta):
        return dict(
            before=dict(key=k),
            after=dict(key="b"),
            available=stamp,
            ndvi=dict(delta=delta),
            ndmi=dict(delta=-delta),
        )

    early = pair("a", "2021-07-31", 0.1)
    group = [pair("z", "2021-08-01", -0.4), early]
    s = dict(
        department="33",
        region="75",
        station="X",
        year=2021,
        dates=["2021-03-22"],
        weather_available="2021-07-01",
        missing=[],
        groups=[group, group],
    )
    when = date(2021, 8, 1)
    row, _ = fb.features(s, when, "dated")
    assert row["pairs"] == [["a", "b"]] and row["x"]["ndvi_change"] == 0.1
    assert fb.features(s, when, "retrospective")[0]["x"]["ndvi_change"] == -0.4
    assert fb.features(s | dict(weather_available="2021-08-01"), when, "retrospective")[0] is None
    assert fb.features(s | dict(missing=[4]), when, "dated")[0] is None
