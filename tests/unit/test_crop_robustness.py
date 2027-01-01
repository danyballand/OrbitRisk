"""Recreate the phase 52 sensitivity checks from the paired July probabilities."""

import csv
import hashlib
import io
import json
from itertools import product
from math import ceil
from statistics import mean
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import crop_comparison, crop_robustness, harvest
from orbitrisk.timeseries import crop_robustness as stats


@pytest.mark.parametrize("size", [2, 3, 4, 5])
def test_exact_whole_campaign_percentiles(size):
    # Unequal numbers of departments. Enumerate ordered draws independently.
    blocks = [
        {"n": i + 1, "gain": {"trees": g}}
        for i, g in enumerate([0.3, -0.05, 0.07, -0.16, 0.12][:size])
    ]
    values = sorted(
        sum(b["gain"]["trees"] * b["n"] for b in sample) / sum(b["n"] for b in sample)
        for sample in product(blocks, repeat=size)
    )
    expected = [values[ceil(p * len(values) / 100) - 1] for p in (5, 95)]
    assert stats.interval(blocks, "trees") == pytest.approx(expected)


def test_seven_year_multiplicities_and_limits():
    draws = stats._draws(7)
    assert len(draws) == 1716
    assert sum(count for _, count in draws) == 823543
    with pytest.raises(ValueError):
        stats._draws(8)


def test_model_choice_never_sees_the_last_season_or_the_present_and_weights_years_equally():
    def card(year, n, trees):
        return dict(year=year, n=n, brier=dict.fromkeys(stats.FIXED, 0.2) | dict(trees=trees))

    history = [card(2020, 10, 0.01), card(2021, 100, 0.30)]
    assert stats.choose(2022, history)["chosen"] == "frequency"
    # Missing Briers on purpose. Accessing a future outcome would fail.
    selected = stats.choose(2023, [*history, dict(year=2022), dict(year=2023), dict(year=2024)])
    assert selected["chosen"] == "trees"
    assert selected["ranking"]["trees"] == pytest.approx(0.155)
    assert selected["history"] == [2020, 2021]
    assert stats.choose(2025, [card(2021, 10, 0.2), card(2023, 10, 0.2)])["chosen"] == "frequency"
    with pytest.raises(ValueError, match="dupliquée"):
        stats.choose(2025, history + history)


@pytest.mark.parametrize("crop", harvest.LABELS)
def test_exports_match_forecasts_and_held_out_scores(crop):
    report = crop_robustness.report(crop)
    phase51 = crop_comparison.report(crop)
    assert report["comparison_version"] == phase51["version"]
    assert report["policy"]["alerts"] is False
    assert ("dated" in report["panels"]) == (crop == "wine")
    with ZipFile(io.BytesIO(crop_robustness.bundle(crop))) as z:
        assert json.loads(z.read("manifest.json")) == report
        digests = json.loads(z.read("sha256.json"))
        assert set(digests) == set(z.namelist()) - {"sha256.json"}
        for k, d in digests.items():
            assert hashlib.sha256(z.read(k)).hexdigest() == d

        def read(name):
            return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))

        models, annual, exclusions, predictions = map(
            read, ("models", "annual", "exclusions", "predictions")
        )
    assert len(models) == len(report["panels"]) * 7
    for panel, data in report["panels"].items():
        baseline = phase51["summary" if panel == "retrospective" else "dated"]
        records = [r for r in predictions if r["panel"] == panel]
        checked = [r for r in records if r["actual"] != ""]
        assert len(records) == data["issued"] == baseline["issued"]
        assert len(checked) == data["n"] == baseline["n"]
        assert sum(int(r["actual"]) for r in checked) == data["positives"]
        assert sum(float(r["calibration_weight"] or 0) > 0 for r in checked) == data["signal_n"]
        assert (
            sum(r["panel"] == panel for r in exclusions)
            == (len(data["years"]) + data["regions"]) * 7
        )
        assert sum(r["panel"] == panel for r in annual) == len(data["years"]) * 7
        assert len({(r["department"], r["year"]) for r in records}) == len(records)
        assert all(r["p_adaptive"] == r["p_" + r["chosen"]] for r in records)
        for m, model in data["models"].items():
            if m in stats.FIXED:
                assert model["brier"] == baseline["brier"][m]

            def score(rows, m=m):
                return mean((float(r["p_" + m]) - int(r["actual"])) ** 2 for r in rows)

            assert model["brier"] == pytest.approx(score(checked))
            assert model["bias"] == pytest.approx(
                mean(float(r["p_" + m]) - int(r["actual"]) for r in checked)
            )
            assert model["gain"] == pytest.approx(
                data["models"]["frequency"]["brier"] - score(checked)
            )
            for dimension in ("region", "year"):
                residuals = []
                for item in data["exclusions"]:
                    if item["dimension"] != dimension:
                        continue
                    retained = [r for r in checked if r[dimension] != str(item["omitted"])]
                    assert len(retained) == item["n"]
                    assert item["brier"][m] == pytest.approx(score(retained))
                    residuals.append(item["gain"][m])
                assert len(residuals) == (
                    data["regions"] if dimension == "region" else len(data["years"])
                )
                assert min(residuals) == model[dimension + "_min"]
                assert max(residuals) == model[dimension + "_max"]
        for year in data["annual"]:
            past = [a for a in data["annual"] if a["year"] <= year["year"] - 2]
            assert year["history"] == [a["year"] for a in past]
            decision = "frequency"
            if len(past) >= 2:
                decision = min(stats.FIXED, key=lambda m: mean(v["brier"][m] for v in past))
            assert year["chosen"] == decision
            assert year["brier"]["adaptive"] == year["brier"][decision]


def test_short_dated_record_cannot_select_a_model_and_large_years_matter():
    v = crop_robustness.report("wine")["panels"]["dated"]
    assert v["n"] == 58 and v["resamples"] == 27 and v["signal_n"] == 18
    assert all(a["chosen"] == "frequency" and a["ranking"] is None for a in v["annual"])
    assert v["models"]["adaptive"]["gain"] == 0
    assert v["models"]["calibrated"]["status"] == "stable"
    assert v["models"]["calibrated"]["brier"] > 0.25
    wheat = crop_robustness.report("wheat")["panels"]["retrospective"]
    assert wheat["models"]["boosting"]["status"] == "fragile"
    omitted = next(r for r in wheat["exclusions"] if r["omitted"] == 2024)
    assert omitted["gain"]["boosting"] < 0 < wheat["models"]["boosting"]["gain"]


@pytest.mark.parametrize("case", ["missing", "future", "invalid", "duplicate", "unseen", "target"])
def test_rejects_noncomparable_data(case):
    rows = [
        dict(
            department=code,
            region=region,
            year=y,
            last_year=y - 2,
            actual=0,
            probabilities=dict.fromkeys(stats.FIXED, 0.25),
            calibrated=False,
            calibration_weight=None,
        )
        for y in (2023, 2024)
        for code, region in [("33", "75"), ("35", "53")]
    ]
    if case == "missing":
        rows[0]["probabilities"].pop("trees")
    elif case == "future":
        rows[0]["last_year"] = 2022
    elif case == "invalid":
        rows[0]["probabilities"]["trees"] = float("nan")
    elif case == "duplicate":
        rows.append(rows[0])
    elif case == "target":
        rows[0]["actual"] = 2
    else:
        for r in rows:
            r["region"] = "75"
    with pytest.raises(ValueError):
        stats.evaluate(rows)
