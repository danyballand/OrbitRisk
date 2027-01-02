"""Check just the two-period condition on the primary cases of the frozen V2 replay."""

import csv
import sys
from collections import defaultdict
from datetime import date
from itertools import pairwise
from operator import itemgetter
from pathlib import Path

from orbitrisk.timeseries.compositing import expected_periods
from orbitrisk.validation.drought import DEFAULT_DROUGHT_VALIDATION_THRESHOLDS

DATA = Path(__file__).resolve().parents[1] / "docs" / "drought"
CUTOFF = DEFAULT_DROUGHT_VALIDATION_THRESHOLDS.max_clear_signal_percentile
KEY = itemgetter("parcel", "summer", "reference")


def read(name):
    with (DATA / name).open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def ordered_grid(case, periods):
    year = int(case["summer"])
    grid = expected_periods(
        start=date(year, 7, 1),
        end=date(year, 8, 31),
        anchor=date(year - 3, 6, 1),
        temporal="P10D",
    )
    ordered = sorted(periods, key=itemgetter("period"))
    # Empty image slots have explicit rows. Never silently compress the grid.
    if [p["period"] for p in ordered] != [f"{a}/{b}" for a, b in grid]:
        raise ValueError(f"Incomplete or duplicated grid for {KEY(case)}")
    return ordered


def rank_low(period, start, end):
    if (
        period["in_episode"] != "True"
        or not start <= period["observed"] <= end
        or period["quality"] in {"missing", "rejected"}
        or not period["ema"]
    ):
        return False
    return float(period["percentile"]) <= CUTOFF if period["percentile"] else None


def persistence(episodes, grid):
    """Return the paired decision and first supporting slots, in grid order."""
    uncertain = False
    for episode in episodes.split("|"):
        start, end = episode.split("/")
        for a, b in pairwise(grid):
            left, right = rank_low(a, start, end), rank_low(b, start, end)
            if left and right:
                return True, a["period"], b["period"]
            if left is not False and right is not False:
                uncertain = True
    return (None if uncertain else False), None, None


def write_results(stream):
    periods = defaultdict(list)
    for row in read("periods.csv"):
        periods[KEY(row)].append(row)
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "parcel",
            "summer",
            "reference",
            "dry",
            "trigger",
            "one_period",
            "two_periods",
            "first_slot",
            "second_slot",
        ]
    )
    for case in read("cases.csv"):
        grid = ordered_grid(case, periods[KEY(case)])
        trigger = case["trigger"]
        if trigger == "True":
            one = case["low"]
            two, first, second = persistence(case["episodes"], grid)
        else:
            # No episode rules out both combinations. Insufficient data stays blank.
            one = two = trigger
            first = second = None
        writer.writerow([*KEY(case), case["dry"], trigger, one, two, first, second])


if __name__ == "__main__":
    write_results(sys.stdout)
