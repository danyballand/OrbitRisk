"""Chronology, geographic holdouts and quantitative yield replay."""

import csv
import hashlib
import io
import json
from datetime import date
from statistics import fmean
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import preharvest as archive
from orbitrisk.timeseries import preharvest as engine
from orbitrisk.timeseries.forecast import _json


@pytest.fixture(scope="module")
def records():
    return archive.Archive()


def test_reference_does_not_read_revised_or_current_yields(records):
    series = records.yields["33"]
    assert engine.reference(series, 2024, date(2024, 5, 1)) == []
    assert [s["year"] for s in engine.reference(series, 2024, date(2024, 6, 1))] == list(
        range(2018, 2023)
    )
    before = engine.reference(series, 2025, date(2025, 7, 1))
    changed = {k: v | dict(value=10000) if k >= 2025 else v for k, v in series.items()}
    assert engine.reference(changed, 2025, date(2025, 7, 1)) == before
    assert len(before) == 5 and max(r["available"] for r in before) < "2025-07-01"


def test_publication_day_and_cloudy_pixels_are_excluded(records):
    shot = archive.example(records)["shots"][0]
    day = date(2025, 7, 1)
    assert engine.optical([shot], 2025, day)
    for extra in (dict(available=None), dict(available=day.isoformat()), dict(valid_pixels=9830)):
        assert engine.optical([shot | extra], 2025, day) == []
    for extra in (dict(ndmi=float("nan")), dict(date="2025-06-02")):
        with pytest.raises(ValueError):
            engine.optical([shot | extra], 2025, day)
    with pytest.raises(ValueError):
        engine.optical([shot, shot], 2025, day)


def test_packet_produces_the_frozen_issue_without_any_final_harvest(records):
    packet = archive.example(records)
    bulletin = archive.predict(records, packet)
    forecast = bulletin["issue"]
    assert {"actual", "drop", "release", "change"}.isdisjoint(forecast)
    original = next(
        r for r in archive.report()["rows"] if r["code"] == "33" and r["as_of"] == packet["as_of"]
    )
    for panel in engine.PANELS:
        for k, estimate in forecast[panel]["predictions"].items():
            assert estimate == pytest.approx(original[panel]["predictions"][k])
    assert bulletin["input_sha256"] == hashlib.sha256(_json(packet)).hexdigest()
    for fit in bulletin["fits"]:
        assert fit["latest"] < packet["as_of"]
        assert all(
            r["region"] != fit["region"]
            and r["station"] not in fit["excluded"]
            and r["available"] < packet["as_of"]
            and r["year"] <= 2023
            and max(r["years"]) < r["year"]
            for r in fit["examples"]
        )


def test_future_target_cannot_change_training_or_output():
    a = archive.Archive()
    packet = archive.example(a)
    before = archive.predict(a, packet)
    for entries in a.yields.values():
        for year in (2024, 2025):
            if year in entries:
                entries[year]["value"] = 1e5
    # N−1 can inform the local reference. Restore only that legitimately known record.
    a.yields["33"][2024] = archive.Archive().yields["33"][2024]
    assert archive.predict(a, packet) == before


@pytest.mark.parametrize("problem", ["station", "date", "day", "weather", "satellite", "target"])
def test_invalid_or_late_input_is_rejected(records, problem):
    packet = json.loads(_json(archive.example(records)))
    raw = packet["weather"]
    if problem == "station":
        raw["station"] = "00000"
    elif problem == "date":
        packet["as_of"] = "2025-09-01"
    elif problem == "day":
        raw["days"][-1]["rain_mm"] = 5
        raw["days"][-1]["rain_valid"] = 8
    elif problem == "weather":
        raw["available"] = raw["sources"][-1]["available"] = packet["as_of"]
    elif problem == "satellite":
        packet["shots"][0]["proof"]["available"] = packet["as_of"]
    else:
        packet["actual"] = 100
    with pytest.raises(ValueError):
        archive.predict(records, packet)


def test_chronological_freeze_before_scoring():
    data = archive.report()
    assert len(data["rows"]) == 96 * 3 * 5
    original = [
        {k: v for k, v in r.items() if k not in ("actual", "change", "release", "drop")}
        for r in data["rows"]
    ]
    assert hashlib.sha256(_json(original)).hexdigest() == data["issued_sha256"]
    assert len(data["pictures"]) == 129
    for row in data["rows"]:
        assert all(
            r["available"] < row["as_of"] and r["year"] < row["year"] for r in row["history"]
        )
        for s in row["shots"]:
            assert s["date"] <= s["available"] < row["as_of"]
            assert int(s["date"][5:7]) == row["month"] - 2
        if row["weather"]:
            assert row["weather"]["through"] <= row["weather"]["available"] < row["as_of"]


@pytest.mark.parametrize("panel,count", [("station", 198), ("image", 21)])
def test_comparison_never_counts_a_missing_forecast_or_outcome(panel, count):
    d = archive.report()
    groups = {
        m: [
            r
            for r in d["rows"]
            if r["month"] == m and r[panel]["predictions"] and r["actual"] is not None
        ]
        for m in engine.MONTHS
    }
    keys = set.intersection(*[{(r["code"], r["year"]) for r in group} for group in groups.values()])
    assert len(keys) == count
    for m, rows in groups.items():
        subset = [r for r in rows if (r["code"], r["year"]) in keys]
        for kind, group in [("all", rows), ("paired", subset)]:
            summary = d["summaries"][panel][str(m)][kind]
            assert summary["n"] == len(group)
            for k in engine.PANELS[panel]:
                estimates = [r[panel]["predictions"][k] for r in group]
                assert all(
                    0 <= p["risk"] <= 1 and 0 <= p["low"] <= p["high"] and p["value"] >= 0
                    for p in estimates
                )
                assert summary["scores"][k]["mae"] == pytest.approx(
                    fmean(
                        abs(r["actual"] - p["value"]) for r, p in zip(group, estimates, strict=True)
                    )
                )
                assert summary["scores"][k]["brier"] == pytest.approx(
                    np.mean(
                        [
                            (r["drop"] - p["risk"]) ** 2
                            for r, p in zip(group, estimates, strict=True)
                        ]
                    )
                )


def test_exports_are_auditable_and_reusable():
    with ZipFile(io.BytesIO(archive.bundle())) as z:
        d = archive.report()
        assert hashlib.sha256(z.read("audit.json")).hexdigest() == d["audit_sha256"]
        data = csv.DictReader(io.StringIO(z.read("predictions.csv").decode("utf-8-sig")))
        rows = list(data)
        assert len(rows) == len(d["rows"]) * 7
        assert all(r["station"] == d["sites"][r["code"]]["station"] for r in rows)
        assert json.loads(z.read("exemple.json"))["code"] == "33"


def test_new_campaign_without_final_outcome_uses_only_delivered_station_data(records):
    # Synthetic calendar shift for a protocol test only. Never written to the report.
    packet = json.loads(_json(archive.example(records)).decode().replace("2025-", "2026-"))
    packet["shots"] = []
    packet["weather"]["year"] = 2026
    row = archive.predict(records, packet)["issue"]
    assert row["year"] == 2026 and row["station"]["predictions"]
    assert max(row["station"]["years"]) <= 2024
    assert row["image"]["predictions"] is None
    assert "actual" not in row
