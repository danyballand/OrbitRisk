"""Threshold arithmetic, calibration and region/year comparisons on held-out forecasts."""

from copy import deepcopy
from statistics import mean

import pytest

from orbitrisk.catalog import wine_calendar, wine_models
from orbitrisk.timeseries import wine_decisions as decisions


def case(year, actual, values):
    issues = []
    for h, v in zip(decisions.HORIZONS, values, strict=True):
        f = dict(
            probabilities=None if v is None else dict.fromkeys(decisions.METHODS, v), effects={}
        )
        issues.append(dict(horizon=h, weather=f))
    return dict(year=year, station="03300", issues=issues, actual=actual)


def test_season_counts_each_harvest_once_and_respects_exact_threshold():
    rows = [
        case(2021, 1, [0.35, 0.61, 0.8, 0.2]),
        case(2022, 0, [0.1, None, 0.349999, 0.35]),
        case(2023, None, [None, 0.5, None, 0.7]),
        case(2024, 0, [None] * 4),
    ]
    result = decisions._score(rows, "weather", None)
    assert (result["total"], result["predicted"], result["n"], result["positives"]) == (4, 3, 2, 1)
    for method in result["methods"].values():
        assert method["brier"] is method["auc"] is method["within_year_auc"] is None
        assert not method["importance"]
        at35 = next(x for x in method["curve"] if x["threshold"] == 35)
        assert at35 == dict(
            threshold=35, tp=1, fp=1, tn=0, fn=0, unverified_alerts=1, precision=0.5, recall=1
        )
    assert [decisions.common(r, "weather") for r in rows] == [True, False, False, False]


def test_empty_scores_and_undefined_denominators_are_not_zero():
    for rows in ([], [case(2025, 0, [0.05] * 4)]):
        method = decisions._score(rows, "weather", 5)["methods"]["forest"]
        assert method["auc"] is method["within_year_auc"] is None
        assert all(m["precision"] is m["recall"] is None for m in method["curve"])
        if not rows:
            assert method["brier"] is None and method["importance"] == {}


def test_rank_only_within_the_same_campaign_and_count_ties_half():
    # 2021 has two pairs (one tie and one win). 2022 has one loss.
    rows = [
        case(2021, 1, [0.85] * 4),
        case(2021, 0, [0.85] * 4),
        case(2021, 0, [0.8] * 4),
        case(2022, 1, [0.1] * 4),
        case(2022, 0, [0.15] * 4),
        case(2023, 1, [0.99] * 4),
    ]
    model = decisions._score(rows, "weather", 5)["methods"]["logit"]
    assert model["within_year_auc"] == 0.5
    assert model["auc"] != model["within_year_auc"]


def test_station_weight_and_non_additive_sensitivity():
    rows = [case(2023, 0, [0.8] * 4), case(2023, 0, [0.8] * 4), case(2024, 1, [0.8] * 4)]
    for r in rows:
        r["issues"][0]["weather"]["effects"] = {"forest": {"rain": 0.3}}
    stats = decisions._score(rows, "weather", 5)
    assert stats["station_years"] == 2
    m = stats["methods"]["forest"]
    assert m["station_brier"] == pytest.approx((0.8**2 + 0.2**2) / 2)
    assert m["brier"] == pytest.approx((2 * 0.8**2 + 0.2**2) / 3)
    effect = m["importance"]["rain"]
    assert effect["brier_gain"] == pytest.approx(0.25 - m["brier"])
    assert effect["mean_abs"] == pytest.approx(0.3)
    assert effect["gain_min"] == pytest.approx(0.25 - 0.8**2)
    assert effect["gain_max"] == pytest.approx(0.25 - 0.2**2)


def test_all_issued_controls_are_reproduced_on_the_same_cases():
    data = wine_models.report()
    ref = wine_calendar.report()
    assert data["calendar_sha256"] == ref["version"]
    assert data["thresholds"] == list(range(10, 81, 5))
    counts = {}
    for panel, control in [("weather", "weather"), ("satellite", "vines")]:
        issued = 0
        for site, original in zip(data["sites"], ref["sites"], strict=True):
            assert site["code"] == original["code"]
            for row, prior in zip(site["seasons"], original["seasons"], strict=True):
                assert row["year"] == prior["year"] and row["actual"] == prior["actual"]
                for i, old in zip(row["issues"], prior["issues"], strict=True):
                    f = i[panel]
                    assert f["reason"] == old[panel]["reason"]
                    p = old[panel]["probabilities"]
                    if p is None:
                        assert f["probabilities"] is None and not f["effects"]
                        continue
                    issued += 1
                    assert f["probabilities"]["frequency"] == p["frequency"]
                    assert f["probabilities"]["logit"] == pytest.approx(p[control], abs=1e-12)
                    for model, effects in f["effects"].items():
                        assert all(
                            -1e-12 <= f["probabilities"][model] - v <= 1 + 1e-12
                            for v in effects.values()
                        )
        counts[panel] = issued
    assert counts == {"weather": 1516, "satellite": 76}


def test_alignment_cannot_silently_drop_or_duplicate_a_forecast():
    data = wine_models.report()
    site = next(s for s in data["sites"] if s["code"] == "33")
    source = deepcopy(next(s for s in wine_calendar.report()["sites"] if s["code"] == "33"))
    predictions = {p: [] for p in decisions.PANELS}
    for r in site["seasons"]:
        for i in r["issues"]:
            for panel in decisions.PANELS:
                if i[panel]["probabilities"] is not None:
                    predictions[panel].append(
                        i[panel]
                        | dict(
                            region=site["region"],
                            station=site["station"],
                            as_of=i["as_of"],
                            department="33",
                            year=r["year"],
                            horizon=i["horizon"],
                        )
                    )
    ref = decisions.align({"sites": [source]}, predictions)
    for r in source["seasons"]:
        r["actual"] = 1 - r["actual"]
    changed = decisions.align({"sites": [source]}, predictions)
    assert [r["issues"] for r in ref[0]["seasons"]] == [r["issues"] for r in changed[0]["seasons"]]
    missing = predictions["weather"].pop()
    with pytest.raises(ValueError, match="manquante"):
        decisions.align({"sites": [source]}, predictions)
    predictions["weather"].extend([missing, missing])
    with pytest.raises(ValueError, match="dupliquée"):
        decisions.align({"sites": [source]}, predictions)


def test_annual_and_overall_threshold_counts_match_raw_probabilities():
    data = wine_models.report()
    for panel, n in (("satellite", 12), ("weather", 269)):
        rows = [
            r
            for s in data["sites"]
            for r in s["seasons"]
            if r["actual"] is not None
            and all(i[panel]["probabilities"] is not None for i in r["issues"])
        ]
        assert len(rows) == n
        pool = data["summary"][panel]["common"]
        for model in decisions.METHODS:
            scores = pool["season"]["methods"][model]["curve"]
            maxima = [max(i[panel]["probabilities"][model] for i in r["issues"]) for r in rows]
            for j, t in enumerate(scores):
                alerts = [r for r, q in zip(rows, maxima, strict=True) if q >= t["threshold"] / 100]
                assert t["tp"] == sum(r["actual"] for r in alerts)
                assert t["tp"] + t["fp"] == len(alerts)
                assert t["tp"] + t["fp"] + t["tn"] + t["fn"] == n
                for key in ("fp", "tp", "fn", "tn"):
                    assert t[key] == sum(
                        annual[panel]["common"]["season"]["methods"][model]["curve"][j][key]
                        for annual in data["annual"].values()
                    )
            for j, stats in enumerate(pool["dates"]):
                measure = stats["methods"][model]
                assert measure["brier"] == pytest.approx(
                    mean(
                        (r["issues"][j][panel]["probabilities"][model] - r["actual"]) ** 2
                        for r in rows
                    )
                )
