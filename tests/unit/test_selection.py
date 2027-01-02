"""Check the frozen choices and every issued probability against the paired forecasts."""

import json
from typing import get_args
from zipfile import ZipFile

import pytest
from replay_assertions import assert_replay

from orbitrisk.catalog import harvest, selection, signals
from orbitrisk.timeseries import selection as experiment


def test_brier_support_and_missed_declines_with_abstention():
    def case(actual, p):
        return dict(
            actual=actual,
            probability=p,
            alert=p >= 0.5 if p is not None else None,
            base=0.3,
            frequency=0.2,
            unfiltered=0.4,
        )

    assert experiment.scores([])["coverage"] is None
    withheld = case(1, None)
    only = experiment.scores([withheld])
    assert only["brier"] is only["frequency_brier"] is only["precision"] is None
    assert only["combined_brier"] == only["overall_frequency"]
    assert only["fn"] == only["missed_abstaining"] == 1
    assert only["recall"] == only["coverage"] == 0
    mixed = experiment.scores([withheld, case(0, 0.5), case(1, 0.8), case(1, 0)])
    assert mixed["brier"] == pytest.approx((0.25 + 0.04 + 1) / 3)
    assert mixed["frequency_brier"] == pytest.approx((0.04 + 2 * 0.64) / 3)
    assert mixed["combined_brier"] == pytest.approx((0.64 + 0.25 + 0.04 + 1) / 4)
    assert (mixed["tp"], mixed["fp"], mixed["fn"], mixed["missed_abstaining"]) == (1, 1, 2, 1)
    assert (mixed["coverage"], mixed["precision"], mixed["recall"]) == (0.75, 0.5, 1 / 3)


@pytest.mark.parametrize("crop", get_args(harvest.Crop))
def test_exact_replay_on_every_campaign_and_region(crop):
    source = signals.report(crop)
    with ZipFile(selection.SNAPSHOT) as archive:
        batches = json.loads(archive.read(f"{crop}/history.json"))
    report = selection.report(crop)
    expected = {k: v for k, v in report.items() if k not in ("version", "files")}
    assert_replay(experiment.evaluate(batches, source), expected)
    for panel, original in zip(report["panels"], source["panels"], strict=True):
        assert len(panel["periods"]) == 16
        for period, paired in zip(panel["periods"], original["periods"], strict=True):
            for row, raw in zip(period["rows"], paired["rows"], strict=True):
                decision = period["decisions"][row["region"]]
                assert row["id"] == raw["id"] and row["actual"] == raw["actual"]
                assert row["last_year"] <= row["year"] - 2
                if decision["status"] == "issued":
                    algo, method = decision["candidate"].split(".")
                    p = raw["predictions"][algo][method]
                    assert row["probability"] == p and row["alert"] == (p >= 0.5)
                    assert max(decision["rank_years"]) < decision["check_year"] <= row["year"] - 2
                    assert decision["check_brier"] < decision["check_frequency"]
                else:
                    assert row["probability"] is row["alert"] is None
        for summary in panel["summary"]:
            stats = summary["scores"]
            assert sum(summary["reasons"].values()) == stats["n"]
            for scope in ("annual", "regional"):
                for key in ("n", "issued", "positives", "missed_abstaining"):
                    assert sum(s[key] for s in summary[scope].values()) == stats[key]
            for year, other in summary["without_year"].items():
                assert other["n"] + summary["annual"][year]["n"] == stats["n"]


def test_mixed_editions_and_duplicate_dates_rejected():
    source = signals.report("wheat")
    with ZipFile(selection.SNAPSHOT) as archive:
        batches = json.loads(archive.read("wheat/history.json"))
    with pytest.raises(ValueError, match="Échéances"):
        experiment.evaluate([batches[0]] * 4, source)
    with pytest.raises(ValueError, match="Signaux"):
        experiment.evaluate(batches, dict(source, version="new"))


def test_first_dates_count_a_harvest_once_with_missing_months_and_multiple_alerts():
    def period(month, p, actual=1):
        row = dict(
            region="24",
            department="28",
            actual=actual,
            change_pct=-11,
            probability=p,
            alert=p >= 0.5 if p is not None else None,
        )
        return dict(year=2024, month=month, rows=[row])

    periods = [period(8, 0.65), period(5, None), period(7, 0.52)]
    data = dict(
        crop="wheat",
        panels=[dict(key="country", periods=periods), dict(key="pilot", periods=[period(8, 0.2)])],
    )
    national, pilot = selection.campaigns(data)
    assert (national["available"], national["issued"]) == (3, 2)
    assert national["first_available"] == "2024-05-01"
    assert national["first_issued"] == national["first_alert"] == "2024-07-01"
    assert pilot["first_alert"] is None and pilot["first_issued"] == "2024-08-01"
    periods.append(period(6, 0.4, actual=0))
    with pytest.raises(ValueError, match="Récolte"):
        selection.campaigns(data)
