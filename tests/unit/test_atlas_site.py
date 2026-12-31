"""Site enrichment uses independent sources on the same clipped regional grid."""

import json
from unittest.mock import Mock

import numpy as np
import pytest
from pydantic import ValidationError
from shapely.geometry import box, mapping

from orbitrisk.catalog import atlas_land, atlas_soil, atlas_terrain, atlas_weather
from orbitrisk.timeseries import atlas

STEP = 1 / 30
ZONE = box(0, -STEP, 2 * STEP, STEP)
QUERY = dict(
    name="Équateur",
    zone=dict(type="Feature", geometry=mapping(ZONE)),
    start=2020,
    end=2021,
    land=False,
)


def grid(west, north, width, height, start, end, progress):
    dims = ((end - start + 1) * 12, height, width)
    return dict(
        source="climate", rain=np.ones(dims), deficit=np.full(dims, 2.0), temp=np.full(dims, 10.0)
    )


def solar(west, north, width, height, start, end, progress):
    progress("read solar")
    values = np.full(((end - start + 1) * 12, height, width), 100.0)
    values[15, 0, 0] += 200  # April 2020, north
    values[9, 1, 0] += 300  # October 2019, south
    values[[13, 25], 1, 0] += 100  # February 2020 and 2021, south
    values[21, 0, 1] = np.nan  # October 2020, affects only the northern long season.
    return dict(source="solar", solar=values)


def terrain(zone, west, north, step, width, height, progress):
    progress("read terrain")
    return dict(
        source="terrain",
        attribution="DSM",
        elevation=np.array([[20.0, 30.0], [0.0, 10.0]]),
        slope=np.full((height, width), 5.0),
        exposure=np.array([[40.0, 10.0], [0.0, 35.0]]),
        samples=np.array([[9, 10], [50, 100]]),
        coverage=np.array([[100.0, 70.0], [100.0, 69.99]]),
    )


def soil(zone, west, north, step, width, height, progress):
    progress("read soil")
    return dict(
        source="soil",
        depth_cm=[0, 5],
        ph=np.array([[6.1, 5.2], [4.3, 7.4]]),
        clay=np.full((height, width), 15.0),
        sand=np.full((height, width), 60.0),
        silt=np.full((height, width), 25.0),
        soc=np.full((height, width), 32.0),
        samples=np.array([[10, 0], [9, 100]]),
        coverage=np.array([[70.0, np.nan], [100.0, 92.5]]),
    )


@pytest.fixture(autouse=True)
def providers(monkeypatch, tmp_path):
    monkeypatch.setattr(atlas, "ROOT", tmp_path)
    monkeypatch.setattr(atlas_land, "land", Mock(side_effect=AssertionError("unexpected imagery")))
    monkeypatch.setattr(atlas_weather, "grid", Mock(side_effect=grid))
    sources = {}
    for package, fetch in ((atlas_weather, solar), (atlas_terrain, terrain), (atlas_soil, soil)):
        sources[fetch.__name__] = Mock(side_effect=fetch)
        monkeypatch.setattr(package, fetch.__name__, sources[fetch.__name__])
    return sources


def run(progress=None):
    return atlas.collect(atlas.Study(**QUERY, site=True), progress or Mock())


def test_solar_daily_energy_duration_weighting_and_leap_year(providers):
    report = run()
    assert not report["warnings"]
    assert providers["solar"].call_args.args[:-1] == (0, STEP, 2, 2, 2019, 2021)
    assert providers["solar"].call_args.args[:-1] == atlas_weather.grid.call_args.args[:-1]
    assert report["site"]["solar"] == {"source": "solar"}
    assert report["layers"]["rain"] == [[12] * 4] * 2
    assert report["layers"]["solar_short"] == [
        [
            round(0.024 * (100 + 200 * 30 / 122), 3),
            2.4,
            round(0.024 * (100 + 300 * 31 / 123), 3),
            2.4,
        ],
        [2.4] * 4,
    ]
    assert report["layers"]["solar_long"] == [
        [
            round(0.024 * (100 + 200 * 30 / 214), 3),
            None,
            round(0.024 * (100 + (300 * 31 + 100 * 29) / 213), 3),
            2.4,
        ],
        [2.4, 2.4, round(0.024 * (100 + 100 * 28 / 212), 3), 2.4],
    ]


def test_site_masks_are_independent_preserve_zero_and_round_trip(providers):
    report = run()
    assert report["query"]["site"]
    site = report["site"]
    assert (site["min_samples"], site["min_coverage"]) == (10, 70)
    assert site["soil"] == dict(source="soil", depth_cm=[0, 5])
    assert site["terrain"] == dict(source="terrain", attribution="DSM")
    for key in ("soil", "terrain"):
        assert providers[key].call_args.args[1:-1] == (0, STEP, STEP, 2, 2)
    values = site["values"]
    assert values["ph"] == [6.1, None, None, 7.4]
    for key, expected in (("clay", 15), ("sand", 60), ("silt", 25), ("soc", 32)):
        assert values[key] == [expected, None, None, expected]
    assert values["elevation"] == [None, 30, 0, None]
    assert values["slope"] == [None, 5, 5, None]
    assert values["exposure"] == [None, 10, 0, None]
    assert values["terrain_samples"] == [9, 10, 50, 100]
    assert values["terrain_coverage"] == [100, 70, 100, 69.99]
    assert values["soil_samples"] == [10, 0, 9, 100]
    assert values["soil_coverage"] == [70, None, 100, 92.5]
    key = atlas.store(report)
    assert json.loads(atlas.load(key))["site"] == site
    assert atlas.recent()[0]["site"] is True


def test_short_season_retained_when_all_long_seasons_have_gaps(providers):
    def short_only(*args):
        data = solar(*args)
        data["solar"][[21, 33], 0, :] = np.nan  # October, north
        data["solar"][[13, 25], 1, :] = np.nan  # February, south
        return data

    providers["solar"].side_effect = short_only
    report = run()
    assert report["layers"]["solar_long"] == [[None] * 4] * 2
    assert report["layers"]["solar_short"][1] == [2.4] * 4
    assert report["site"]["solar"]["source"] == "solar"


@pytest.mark.parametrize("failed", ["solar", "terrain", "soil"])
def test_one_failed_site_source_preserves_remaining_data(providers, failed):
    providers[failed].side_effect = OSError("interruption")
    report = run()
    assert len(report["warnings"]) == 1
    assert report["layers"]["temp_long"] == [[10] * 4] * 2
    assert set(report["site"]).intersection(providers) == set(providers) - {failed}
    assert ("solar_long" in report["layers"]) == (failed != "solar")
    assert ("elevation" in report["site"]["values"]) == (failed != "terrain")
    assert ("ph" in report["site"]["values"]) == (failed != "soil")


def test_all_empty_site_sources_leave_climate_only(providers):
    def absent(fetch):
        def masked(*args):
            source = fetch(*args)
            source["solar" if fetch is solar else "coverage"][:] = np.nan
            return source

        return masked

    for fetch in (solar, soil, terrain):
        providers[fetch.__name__].side_effect = absent(fetch)
    report = run()
    assert "site" not in report and "solar_short" not in report["layers"]
    assert report["query"]["site"] and len(report["warnings"]) == 3
    assert report["layers"]["rain"] == [[12] * 4] * 2
    atlas.store(report)
    assert not atlas.recent()[0]["site"]


@pytest.mark.parametrize("source", ["solar", "terrain", "soil"])
def test_cancel_inside_each_provider_propagates(providers, source):
    def interrupt(step, message):
        if message == "read " + source:
            raise atlas.Cancelled

    with pytest.raises(atlas.Cancelled):
        run(interrupt)
    names = list(providers)
    assert [key for key, mock in providers.items() if mock.called] == names[
        : names.index(source) + 1
    ]
    assert atlas.recent() == []


def test_legacy_queries_and_archives_keep_their_keys(providers):
    with pytest.raises(ValidationError):
        atlas.Study(**QUERY, site="yes")
    old = atlas.collect(atlas.Study(**QUERY), Mock())
    assert "site" not in old["query"] and "site" not in old
    assert not any(key.startswith("solar") for key in old["layers"])
    key = atlas.store(old)
    explicit = atlas.collect(atlas.Study(**QUERY, site=False), Mock())
    assert atlas.store(explicit) == key
    assert not any(mock.called for mock in providers.values())
    assert not atlas_land.land.called
    assert "site" not in json.loads(atlas.load(key))
