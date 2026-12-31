"""Export the five frozen signal experiments and their matched scores across crops."""

import argparse
import json
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import harvest, signals


def comparison(reports: dict[str, signals.Data]) -> str:
    """A self-contained comparison that also works without the local API."""
    panels = {
        crop: {
            panel["key"]: {
                str(summary["month"]): {
                    key: summary[key] for key in ("scores", "annual", "stability")
                }
                for summary in panel["summary"]
            }
            for panel in data["panels"]
        }
        for crop, data in reports.items()
    }
    template = Path(__file__).with_name("signals_report.html").read_text(encoding="utf-8")
    payload = json.dumps(panels, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return template.replace("__SIGNAL_DATA__", payload.replace("<", r"\u003c"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase30"))
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    rows: list[signals.Data] = []
    reports: dict[str, signals.Data] = {}
    for crop in get_args(harvest.Crop):
        data = signals.report(crop)
        reports[crop] = data
        destination = out / f"signaux-{crop}.zip"
        destination.write_bytes(signals.bundle(crop))
        print(destination, data["version"][:10], flush=True)
        rows.extend(dict(crop=crop, **row) for row in signals.scores(data))
    (out / "bilan.html").write_text(comparison(reports), encoding="utf-8")
    (out / "scores.csv").write_bytes(signals.csv_table(rows))


if __name__ == "__main__":
    main()
