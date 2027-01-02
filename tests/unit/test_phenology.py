"""Reproduce the probabilities, fixed-budget rankings and comparisons independently."""

import json
from itertools import product
from math import ceil, exp, fsum
from typing import get_args
from zipfile import ZipFile

import pytest
from replay_assertions import assert_replay

from orbitrisk.catalog import harvest, phenology
from orbitrisk.timeseries import phenology as analysis
from orbitrisk.timeseries.phenology_models import METHODS


def test_priority_is_fixed_before_outcomes_and_ties_are_stable():
    rows = [
        dict(department=f"{i:02}", predictions=dict.fromkeys(METHODS, 0.2))
        for i in range(11, 0, -1)
    ]
    rows[0]["predictions"]["calendar"] = 0.21
    assert analysis.prioritize(rows) == 2
    for r in rows:
        assert r["selected"]["base"] == (r["department"] in ("01", "02"))
        assert r["selected"]["calendar"] == (r["department"] in ("01", "11"))
        r.update(actual=int(r["department"] == "11"), frequency=0.1, year=2022)
    result = analysis.scores(rows)
    assert result["methods"]["base"]["tp"] == 0
    assert result["methods"]["calendar"]["tp"] == 1
    assert result["methods"]["calendar"]["expected"] == pytest.approx(2 / 11)
    assert analysis.scores([])["methods"]["calendar"]["recall"] is None
    with pytest.raises(ValueError):
        analysis.prioritize(rows + [rows[0]])
    with pytest.raises(ValueError):
        analysis.prioritize(rows, 0)
    rows[0]["predictions"]["base"] = float("nan")
    with pytest.raises(ValueError):
        analysis.prioritize(rows)


def test_random_bands_match_enumeration_and_stratified_draws():
    assert analysis.random_range([(6, 6, 3), (100, 0, 9)]) == (3, 3)
    # A fair binary choice in each of 8 groups with one hit and one miss.
    possible = sorted(sum(h) for h in product([0, 1], repeat=8))
    assert analysis.random_range([(2, 1, 1)] * 8) == (possible[6], possible[249]) == (1, 7)
    with pytest.raises(ValueError):
        analysis.random_range([(4, 5, 1)])


def logit(x, fit):
    terms = zip(fit["features"], fit["mean"], fit["scale"], fit["coef"], strict=True)
    z = fit["intercept"] + fsum((x[k] - mean) / scale * weight for k, mean, scale, weight in terms)
    return 1 / (1 + exp(-z))


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_all_published_scores_replay_on_the_same_harvest_cases(crop):
    data = phenology.report(crop)
    assert len(data["periods"]) == 28
    with ZipFile(phenology.SNAPSHOT) as z:
        folds = {
            (r["year"], r["month"], r["region"]): r
            for r in json.loads(z.read(f"{crop}/folds.json"))
        }
    assert len(folds) == 28 * 13
    for p in data["periods"]:
        rows = p["rows"]
        assert p["budget"] == ceil(len(rows) / 10)
        for method in METHODS:
            top = sorted(rows, key=lambda r: (-r["predictions"][method], r["department"]))[
                : p["budget"]
            ]
            assert {r["id"] for r in top} == {r["id"] for r in rows if r["selected"][method]}
        for r in rows:
            fold = folds[p["year"], p["month"], r["region"]]
            assert not set(fold["train_departments"]).intersection(fold["test_departments"])
            assert r["last_year"] == max(fold["train_years"]) <= p["year"] - 2
            assert len(r["series"]) == p["month"] - 2
            assert all(s["years"] <= p["year"] - 2009 for s in r["series"])
            assert set(fold["models"]) == {"base", "calendar", "trajectory"}
            expected = {k: logit(r["x"], fit) for k, fit in fold["models"].items()}
            expected["blend"] = 0.25 * expected["trajectory"] + 0.75 * r["frequency"]
            assert r["predictions"] == pytest.approx(expected, abs=1e-12)
    assert_replay(analysis.with_budget(data, 10)["summary"], data["summary"])


def test_other_monitoring_shares_leave_model_scores_and_default_report_unchanged():
    original = phenology.report("wheat")
    small = analysis.with_budget(original, 5)
    large = analysis.with_budget(original, 20)
    for a, b, c in zip(small["periods"], original["periods"], large["periods"], strict=True):
        assert a["budget"] < b["budget"] < c["budget"]
        for method in METHODS:

            def subset(period, key):
                return {r["department"] for r in period["rows"] if r["selected"][key]}

            assert subset(a, method) < subset(b, method) < subset(c, method)
    for other in (small, large):
        for s, t in zip(original["summary"], other["summary"], strict=True):
            for method in METHODS:
                assert (
                    s["scores"]["methods"][method]["brier"]
                    == t["scores"]["methods"][method]["brier"]
                )
