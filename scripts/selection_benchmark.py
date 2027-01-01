"""Export the five frozen selection experiments, audit tables and offline report."""

import argparse
import json
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import harvest, selection
from orbitrisk.catalog.signals import csv_table


def comparison(reports: dict[str, selection.Data]) -> str:
    """Include just the month and campaign summaries needed by the local page."""
    panels = {
        crop: {
            panel["key"]: {
                s["month"]: {"all": s["scores"], **s["annual"]} for s in panel["summary"]
            }
            for panel in data["panels"]
        }
        for crop, data in reports.items()
    }
    template = Path(__file__).with_name("selection_report.html").read_text(encoding="utf-8")
    payload = json.dumps(panels, allow_nan=False, separators=(",", ":"))
    return template.replace("__SELECTION_DATA__", payload.replace("<", r"\u003c"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase31"))
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    scores: list[selection.Data] = []
    decisions: list[selection.Data] = []
    campaigns: list[selection.Data] = []
    reports = {}
    for crop in get_args(harvest.Crop):
        data = selection.report(crop)
        reports[crop] = data
        destination = out / f"selection-{crop}.zip"
        destination.write_bytes(selection.bundle(crop))
        print(destination, data["version"][:10], flush=True)
        campaigns.extend(selection.campaigns(data))
        decisions.extend(dict(crop=crop, **row) for row in selection.decisions(data))
        scores.extend(dict(crop=crop, **row) for row in selection.scores(data))
    (out / "bilan.html").write_text(comparison(reports), encoding="utf-8")
    (out / "decisions.csv").write_bytes(csv_table(decisions))
    (out / "campaigns.csv").write_bytes(csv_table(campaigns))
    (out / "scores.csv").write_bytes(csv_table(scores))


if __name__ == "__main__":
    main()
