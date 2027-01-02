"""Verify the offline two-period comparison, without changing production decisions."""

import csv
from io import StringIO
from pathlib import Path
from runpy import run_path

import pytest

ROOT = Path(__file__).parents[2]
CHECK = run_path(str(ROOT / "scripts" / "check_drought_persistence.py"))
persistence = CHECK["persistence"]
EPISODE = "2021-07-04/2021-07-24"


def slot(day, **changes):
    return {
        "period": str(day),
        "observed": f"2021-07-{day:02}",
        "quality": "good",
        "ema": "0.12",
        "percentile": "0.25",
        "in_episode": "True",
        **changes,
    }


def test_inclusive_rank_and_same_episode_on_grid_instead_of_acquisition_distance():
    grid = [slot(4, quality="poor"), slot(6)]
    assert persistence(EPISODE, grid) == (True, "4", "6")
    split = "2021-07-01/2021-07-04|2021-07-06/2021-07-24"
    assert persistence(split, grid) == (False, None, None)


@pytest.mark.parametrize(
    "change",
    [
        {"quality": "missing", "observed": ""},
        {"quality": "rejected"},
        {"ema": ""},
        {"in_episode": "False"},
        {"percentile": "0.250001"},
    ],
)
def test_no_pair_across_a_break(change):
    grid = [slot(4), slot(14, **change), slot(24)]
    assert persistence(EPISODE, grid) == (False, None, None)


def test_missing_rank_leaves_possible_pair_unknown_unless_another_pair_qualifies():
    grid = [slot(4, percentile=""), slot(14)]
    assert persistence(EPISODE, grid) == (None, None, None)
    assert persistence(EPISODE, [*grid, slot(24)]) == (True, "14", "24")


def test_published_comparison_uses_only_primary_cases_and_preserves_unknowns():
    stream = StringIO()
    CHECK["write_results"](stream)
    assert stream.getvalue() == (ROOT / "docs/drought/persistence.csv").read_text()
    stream.seek(0)
    rows = list(csv.DictReader(stream))
    assert len(rows) == len({(r["parcel"], r["summer"]) for r in rows}) == 30
    assert {r["reference"] for r in rows if r["summer"] == "2023"} == {"2020|2021|2022"}
    assert sum(not r["trigger"] for r in rows) == 3
    for row in rows:
        assert bool(row["trigger"]) == bool(row["one_period"]) == bool(row["two_periods"])
        assert (row["two_periods"] == "True") == bool(row["first_slot"] and row["second_slot"])
        if row["two_periods"] == "True":
            assert row["trigger"] == row["one_period"] == "True"
    for dry, counts in [("False", (13, 10, 4, 3)), ("True", (12, 12, 9, 7)), ("", (2, 1, 1, 1))]:
        cases = [r for r in rows if r["dry"] == dry and r["trigger"]]
        totals = [
            sum(r[k] == "True" for r in cases) for k in ("trigger", "one_period", "two_periods")
        ]
        assert (len(cases), *totals) == counts
