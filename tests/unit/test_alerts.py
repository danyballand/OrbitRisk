"""Chronological decision, matched map, abstention and cumulative event invariants."""

import csv
import hashlib
import io
import json
import math
from collections import Counter
from copy import deepcopy
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from replay_assertions import assert_replay

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.catalog import alerts, season
from orbitrisk.timeseries import alert_calibration as calibration
from orbitrisk.timeseries import alerts as replay

CROPS = ("wheat", "wine", "maize", "potato", "carrot")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    return TestClient(
        app,
        base_url="http://localhost",
        client=("127.0.0.1", 12345),
        headers={"X-API-Key": "dev-orbitrisk-key"},
    )


@pytest.mark.parametrize("suffix", ["", "/export"])
def test_alerts_are_local_and_authenticated(client, monkeypatch, suffix):
    path = "/v2/alerts/wheat" + suffix
    assert TestClient(app).get(path).status_code == 401
    assert client.get(path, headers={"host": "example.org"}).status_code == 403
    assert client.get(path.replace("wheat", "rice")).status_code == 422
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.get(path).status_code == 403


def _assert_calibrated_alert(row, recalculated):
    assert_replay(recalculated, row["calibrated"])
    threshold = row["threshold"]
    if threshold is None:
        assert row["alert"] is None
    else:
        assert row["alert"] is (row["calibrated"] >= threshold)
        assert row["alert"] is (recalculated >= threshold)


def test_roundoff_must_not_change_an_alert_at_the_threshold():
    row = dict(calibrated=0.5, threshold=0.5, alert=True)
    _assert_calibrated_alert(row, math.nextafter(0.5, 1.0))
    with pytest.raises(AssertionError):
        _assert_calibrated_alert(row, math.nextafter(0.5, 0.0))


@pytest.mark.parametrize("crop", CROPS)
def test_all_actual_decisions_and_periods_are_consistent(crop):
    data = alerts.report(crop)
    assert data["crop"] == crop and data["policy"]["verified_historical_availability"] is False
    assert len(data["periods"]) == 20
    unique = {}
    common = {}
    by_case = {}
    for period in data["periods"]:
        year, month = period["year"], period["month"]
        rows = period["rows"]
        cal = period["calibration"]
        key = year, month
        assert key not in unique
        unique[key] = period
        assert len(rows) == len({r["department"] for r in rows})
        assert cal["cutoff"] == f"{year}-{month:02d}-01"
        assert all(y <= year - 2 for y in cal["years"])
        if cal["status"] == "ok":
            assert len(cal["years"]) >= 3
            assert cal["positives"] >= 10 and cal["negatives"] >= 10
            assert cal["historical"]["fpr"] <= 0.2 and 0.01 <= cal["threshold"] <= 0.99
        else:
            assert cal["threshold"] is None
            assert period["scores"]["alert"]["n"] == 0 and cal["reason"]
        for row in rows:
            assert row["year"] == year and row["month"] == month
            assert row["actual"] == int(row["change_pct"] <= -10 + 1e-10)
            assert row["observed_through"] == period["observed_through"]
            assert row["threshold"] == cal["threshold"]
            if cal["status"] == "insufficient":
                assert row["calibrated"] is row["alert"] is None and not row["paired"]
            else:
                _assert_calibrated_alert(row, calibration.apply(cal, row["balanced"]))
            if row["paired"]:
                case = year, row["department"]
                common.setdefault(month, set()).add(case)
                by_case.setdefault(case, []).append(row)
    assert set(common) == {5, 6, 7, 8}
    assert common[5] == common[6] == common[7] == common[8]
    assert len(data["first_alerts"]) == len(common[5])
    for event in data["first_alerts"]:
        rows = by_case[event["year"], event["department"]]
        assert len(rows) == 4 and {r["actual"] for r in rows} == {event["actual"]}
        assert event["decisions"] == sum(r["alert"] is not None for r in rows)
        assert event["first_alert"] == min((r["month"] for r in rows if r["alert"]), default=None)
    totals = Counter()
    for s in data["summary"]:
        a = s["scores"]["alert"]
        assert a["n"] == len(by_case) == s["decided"]["alert"]["n"] + s["abstentions"]
        assert a["brier"] == s["scores"]["calibrated"]["brier"]
        assert a["tp"] + a["fn"] == a["positives"]
        assert a["tn"] + a["fp"] == a["n"] - a["positives"]
        assert a["tp"] == sum(v["alert"]["tp"] for v in s["annual"].values())
        for y, without in s["without_year"].items():
            for field in ("tp", "fn", "fp", "tn", "n"):
                assert without["alert"][field] + s["annual"][y]["alert"][field] == a[field]
        early = s["early"]
        for label in ("tp", "fp"):
            totals[label] += early["first_" + label]
            assert early[label] == totals[label]
        assert early["no_decisions"] == sum(
            not any(r["alert"] is not None and r["month"] <= s["month"] for r in rows)
            for rows in by_case.values()
        )


def test_abstentions_never_turn_into_explicit_negatives_on_the_map(client):
    data = client.get("/v2/alerts/wheat").raise_for_status().json()
    may = data["summary"][0]
    assert may["abstentions"] == may["scores"]["alert"]["n"]
    assert may["scores"]["alert"]["fn"] == may["scores"]["raw"]["positives"] > 0
    assert may["decided"]["alert"]["n"] == 0
    assert all(r["alert"] is None for p in data["periods"] if p["month"] == 5 for r in p["rows"])
    june = data["summary"][1]
    assert june["scores"]["alert"]["tp"] == 64
    assert june["scores"]["alert"]["fp"] == 98
    assert june["scores"]["alert"]["fpr"] > 0.2
    assert june["without_year"]["2024"]["alert"]["tp"] == 5


def test_future_or_current_labels_do_not_change_a_calibration_or_a_decision():
    records = []
    for year in range(2017, 2025):
        for i in range(1, 13):
            records.append(
                dict(
                    department=f"{i:02}",
                    year=year,
                    month=6,
                    actual=i % 2,
                    available_on=None,
                    undated=True,
                    raw=0.3,
                    balanced=0.8 if i % 2 else 0.2,
                    observed_through=f"{year}-04-30",
                    as_of=f"{year}-06-01",
                )
            )
    fold = dict(year=2023, month=6, train_n=40, train_positives=20, error=None, test_n=12)
    original = replay._period(records, fold)
    assert original["calibration"]["status"] == "ok"
    for r in records:
        if r["year"] >= 2022:
            r["actual"] = 1 - r["actual"]
    changed = replay._period(records, fold)
    assert original["calibration"] == changed["calibration"]
    assert [r["alert"] for r in original["rows"]] == [r["alert"] for r in changed["rows"]]
    assert original["scores"] != changed["scores"]


def test_unpaired_late_gap_affects_only_matching_not_early_predictions():
    periods = [
        dict(
            month=m,
            rows=[dict(year=2024, month=m, department="28", calibrated=0.4, actual=1, alert=True)],
        )
        for m in replay.MONTHS
    ]
    incomplete = deepcopy(periods)
    incomplete[-1]["rows"].clear()
    assert replay._match(periods)[5][2024, "28"]["paired"]
    early = replay._match(incomplete)[5][2024, "28"]
    assert not early["paired"] and early["alert"]
    periods[-1]["rows"][0]["actual"] = 0
    with pytest.raises(ValueError, match="cible"):
        replay._match(periods)


@pytest.mark.parametrize("crop", CROPS)
def test_archive_reconstructs_calibration_and_common_sentinel_sample(crop, client):
    response = client.get(f"/v2/alerts/{crop}/export").raise_for_status()
    assert response.headers["content-type"] == "application/zip"
    with ZipFile(io.BytesIO(response.content)) as z:

        def read(name):
            return list(csv.DictReader(io.StringIO(z.read(name + ".csv").decode())))

        doc = json.loads(z.read("manifest.json"))
        assert doc == alerts.report(crop)
        for file, digest in doc["files"].items():
            assert hashlib.sha256(z.read(file)).hexdigest() == digest
        assert len(read("thresholds")) == 20 and len(read("cumulative")) == 4
        assert len(read("predictions")) == sum(len(p["rows"]) for p in doc["periods"])
        assert len(read("first_alerts")) == len(doc["first_alerts"])
        folds = json.loads(z.read("folds.json"))
        assert len(folds) == 48
        assert all(f["last_year"] is None or f["last_year"] <= f["year"] - 2 for f in folds)
        read_history = read("history")
        for p in doc["periods"]:
            cal = p["calibration"]
            available = [
                r
                for r in read_history
                if int(r["month"]) == p["month"]
                and int(r["year"]) <= p["year"] - 2
                and r["available_on"] <= cal["cutoff"]
            ]
            assert len(available) == cal["n"]
            assert sum(int(r["actual"]) for r in available) == cal["positives"]
            assert sum(r["undated"] == "True" for r in available) == cal["undated"]
        if crop in ("wheat", "wine"):
            old = season.report(crop)
            assert doc["pilot"]["version"] == old["version"]
            assert {r["department"] for r in read("pilot")} <= set(doc["pilot_codes"])
            for horizon in doc["pilot"]["horizons"]:
                assert len({m["n"] for m in horizon["scores"].values()}) == 1
                assert all(r["paired"] and 0 <= r["sentinel"] <= 1 for r in horizon["rows"])
        else:
            assert doc["pilot"] is None and "pilot.csv" not in z.namelist()
