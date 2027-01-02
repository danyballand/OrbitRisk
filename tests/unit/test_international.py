import hashlib
import io
import json
from datetime import date
from zipfile import ZipFile

import numpy as np
import pytest

from orbitrisk.catalog import global_weather_build as climate
from orbitrisk.catalog import international as study


def test_regional_seasons_and_december_decision():
    calendar, keep, length = climate.footprint(
        np.array([9, 10, 11, 12, 1], dtype="u1"),
        np.array([1, 2, 1, 12, 1], dtype="u1"),
        np.array([5, 2, 2, 1, 2], dtype=float),
    )
    assert calendar["harvest"] == 1
    assert calendar["sow"] == 9
    assert keep.tolist() == [True, True, False, False, False]
    assert length.tolist() == [3, 2]
    assert climate.deadline(2025, 1) == date(2024, 12, 1)


def test_common_cells_across_eleven_seasons_and_no_future_weather():
    data = {k: np.ones((540, 4)) for k in ("pre", "tmp", "pet")}
    data["supported"] = np.ones((540, 4), dtype=bool)
    # Sep–Nov 2024 for the January 2025 harvest. A station gap in 2014
    # excludes the fourth cell from both current and reference seasons.
    data["supported"][(2014 - 1981) * 12 + 8, 3] = False
    data["pre"][:, 3] = 100
    data["pre"][-14, 0] = 9
    data["pre"][-13:] = 999

    def last():
        return climate.track(data, np.arange(4), np.array([2.0, 1.0, 1.0, 6.0]), np.full(4, 3), 1)[
            -1
        ]

    row = last()
    assert row["through"] == "2024-11-30"
    assert (row["cells"], row["coverage"]) == (3, 40)
    assert row["observed"]["rain_mm"] == 7
    assert row["x"]["rain_mm"] == 4
    data["supported"][-16, 2] = False
    assert last()["x"] is None


def test_yield_embargo_and_missing_reference():
    records = {
        iso: {y: {"value": 2 + (y % 5)} for y in range(1981, 2026)}
        for iso in ("BRA", "ARG", "FRA", "USA")
    }
    obs = {
        iso: {r["year"]: r for r in site["series"]}
        for iso, site in study.weather()["crops"]["maize"].items()
        if iso in records
    }
    before, evidence = study.simulate("maize", records, obs)
    assert any(r["predictions"] for r in before if r["year"] == 2025)
    for series in records.values():
        del series[2024], series[2025]
    assert (before, evidence) == study.simulate("maize", records, obs)
    del records["BRA"][2023]
    assert study.prepare("BRA", "maize", 2025, records["BRA"], obs["BRA"][2025])["base"] is None


def test_audit_and_common_scores():
    with ZipFile(io.BytesIO(study.bundle("maize"))) as archive:
        hashes = json.loads(archive.read("sha256.json"))
        for name, digest in hashes.items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        manifest = json.loads(archive.read("manifest.json"))
        assert hashes["audit.json"] == manifest["audit_sha256"]
        audit = json.loads(archive.read("audit.json"))
    for year, epoch in audit["epochs"].items():
        history = audit["train"][: epoch["train_end"]]
        assert max(r["year"] for r in history) <= int(year) - 2
        assert all(f["iso"] not in f["countries"] for f in epoch["folds"])
    issued = [r for r in manifest["rows"] if r["predictions"]]
    verified = [r for r in issued if r["actual"] is not None]
    assert manifest["scores"]["n"] == len(verified) == 1923
    assert manifest["official"]["n"] == sum(r["flag"] == "A" for r in verified)
    assert len(issued) == manifest["scores"]["issued"]
    for method, result in manifest["scores"]["metrics"].items():
        errors = [abs(r["predictions"][method] - r["actual"]) for r in verified]
        assert result["mae"] == pytest.approx(sum(errors) / len(errors))
