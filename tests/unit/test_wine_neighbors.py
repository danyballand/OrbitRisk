"""Spatial holdout comparisons, eligibility rules and sensitivity to duplicates."""

from math import nan

import pytest
from pyproj import Geod

from orbitrisk.catalog import wine_local, wine_models
from orbitrisk.timeseries import wine_neighbors as wn


def site(code, station, lon):
    return dict(code=code, station=station, lon=lon, lat=45)


def row(code, actual, p, station="A", year=2024):
    return dict(
        department=code,
        region="75",
        station=station,
        year=year,
        horizon=7,
        panel="dated",
        actual=actual,
        probabilities=None if p is None else dict.fromkeys(wn.MODELS["dated"], p),
    )


def test_graph_is_symmetric_sorted_geodesic_and_cutoff_is_inclusive():
    sites = [site("33", "A", 0), site("40", "A", 0.5), site("47", "B", 1), site("04", "C", 4)]
    radius = Geod(ellps="WGS84").inv(0, 45, 1, 45)[2] / 1000
    graph = wn.neighbors(sites[::-1], radius)
    assert graph == wn.neighbors(sites, radius)
    assert [r["code"] for r in graph["33"]] == ["40", "47"]
    assert graph["33"][0]["same_station"]
    assert graph["33"][1]["km"] == radius
    assert graph["47"][1]["code"] == "33"
    assert graph["04"] == []
    assert len(wn.neighbors(sites, radius - 1e-8)["33"]) == 1
    with pytest.raises(ValueError):
        wn.neighbors(sites + [sites[0]])
    with pytest.raises(ValueError):
        wn.neighbors(sites + [site("21", "X", nan)])


def test_matching_by_panel_date_and_unordered_pair_never_counts_a_reverse_match():
    graph = wn.neighbors([site("33", "A", 0), site("47", "B", 1)])
    a, b = row("33", 1, 0.41), row("47", 0, 0.41 + 1e-13, "B")
    cases = [b, a, a | dict(year=2023), b | dict(horizon=8), b | dict(panel="extended")]
    links = wn.pairs(cases, graph)
    assert len(links) == 1 and links[0]["results"]["local"] == 0.5
    assert wn.evaluate(cases, links, "dated", 7)["methods"]["raw"]["ties"] == 1
    with pytest.raises(ValueError):
        wn.pairs([*cases, a], graph)


@pytest.mark.parametrize(
    ("actual", "p", "station", "reason"),
    [
        (1, 0.1, "A", "same_station_and_outcome"),
        (0, 0.1, "A", "same_station"),
        (1, 0.2, "B", "same_outcome"),
        (None, 0.1, "B", "unknown"),
        (0, None, "B", "missing"),
    ],
)
def test_an_ineligible_pair_is_never_an_error_or_a_tie(actual, p, station, reason):
    graph = wn.neighbors([site("33", "A", 0), site("40", station, 0.5)])
    sample = [row("33", 1, 0.7), row("40", actual, p, station)]
    pairs = wn.pairs(sample, graph)
    assert pairs[0]["reason"] == reason and not pairs[0]["results"]
    stats = wn.evaluate(sample, pairs, "dated", 7)
    assert stats["pairs"] == 0 and stats["methods"]["raw"]["near_auc"] is None
    assert stats["same_station"] == int(reason == "same_station")
    assert stats["same_outcome"] == int(reason == "same_outcome")


def test_station_and_year_weighting_and_orientation():
    sites = [site("33", "A", 0), site("40", "B", 0.1), site("47", "B", 0.2), site("24", "C", 0.3)]
    cases = [
        row("33", 0, 0.5),
        row("40", 1, 0.6, "B"),
        row("47", 1, 0.9, "B"),
        row("24", 1, 0.2, "C"),
        row("33", 1, 0.1, "A", 2025),
        row("24", 0, 0.3, "C", 2025),
    ]
    pairs = wn.pairs(cases, wn.neighbors(sites))
    s = wn.evaluate(cases, pairs, "dated", 7)
    assert s["pairs"] == 4 and s["station_pairs"] == 3 and s["departments"] == 4
    m = s["methods"]["local"]
    assert m["wins"] == 2 and m["losses"] == 2 and m["near_auc"] == 0.5
    assert m["station_auc"] == pytest.approx(1 / 3)
    assert m["year_auc"] == pytest.approx(1 / 3)


def test_real_archive_reconciles_months_and_controls():
    data = wine_local.report()
    assert [s["n"] for s in data["summary"]["dated"]] == [333, 323, 285, 258]
    assert [s["pairs"] for s in data["summary"]["extended"]] == [259, 238, 191, 165]
    july = data["summary"]["dated"][2]
    assert (july["pairs"], july["station_pairs"]) == (196, 99)
    assert july["methods"]["frost"]["wins"] == 117
    assert july["methods"]["raw"]["wins"] == 85
    for group in data["summary"].values():
        for stats in group:
            assert stats["n"] <= stats["predicted"] <= stats["total"]
            for m in stats["methods"].values():
                assert m["wins"] + m["losses"] + m["ties"] == stats["pairs"]
                assert m["gain_vs_raw"] == pytest.approx(
                    m["near_auc"] - stats["methods"]["raw"]["near_auc"]
                )
    for r in data["sensitivity"]:
        baseline = data["summary"][r["panel"]][r["horizon"] - 5]
        if r["scope"].startswith("without_"):
            annual = data["annual"][r["scope"][-4:]][r["panel"]][r["horizon"] - 5]
            assert r["pairs"] == baseline["pairs"] - annual["pairs"]
            assert (
                r["wins"]
                == baseline["methods"][r["model"]]["wins"] - annual["methods"][r["model"]]["wins"]
            )


def test_alignment_rejects_late_evidence_and_unpaired_predictions():
    site = next(s for s in wine_models.report()["sites"] if s["code"] == "33")
    new = next(s for s in wine_local.report()["sites"] if s["code"] == "33")
    original = site["seasons"][-1]["issues"][2]
    r = new["seasons"][-1]["issues"][2] | dict(station=site["station"], region=site["region"])
    for bad in (
        None,
        r | dict(available="2025-07-01"),
        r | dict(years=[2024, 2025]),
        r | dict(frost_dates=["2025-06-01"]),
        r | dict(extended=r["extended"] | dict(probabilities={"raw": 0.1})),
    ):
        with pytest.raises(ValueError):
            wn._issue(site, 2025, original, bad)
