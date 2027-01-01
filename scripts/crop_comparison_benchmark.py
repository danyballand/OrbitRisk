"""Export the five retrospective experiments and the separate dated wine check."""

import argparse
import json
from pathlib import Path
from typing import Any, get_args
from zipfile import ZipFile

from orbitrisk.catalog import crop_comparison, harvest
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries import crop_comparison as compare
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    scores, predictions = [], []
    studies: Data = {}
    names: dict[str, str] = {}
    for crop in get_args(harvest.Crop):
        report = crop_comparison.report(crop)
        scores.extend(crop_comparison.scores(report))
        archive = out / f"crop-comparison-{crop}.zip"
        archive.write_bytes(crop_comparison.bundle(crop))
        names.update({site["code"]: site["name"] for site in report["sites"]})
        panels = {"retrospective": compare.rows(report["sites"])}
        if report["dated"]:
            with ZipFile(archive) as z:
                panels["dated"] = json.loads(z.read("dated_predictions.json"))
        for panel, rows in panels.items():
            retro = panel == "retrospective"
            result = report if retro else report["dated_detail"]
            compact = []
            for row in rows:
                predictions.append(
                    dict(crop=crop, panel=panel, name=names[row["department"]])
                    | crop_comparison.flatten(row)
                )
                compact.append(
                    {
                        k: row[k]
                        for k in (
                            "department",
                            "year",
                            "actual",
                            "change_pct",
                            "probabilities",
                            "calibrated",
                            "calibration_weight",
                            "reason",
                        )
                    }
                )
            studies[crop if retro else "dated"] = dict(
                label=report["label"] if retro else "Vigne · contrôle daté",
                version=report["version"],
                summary=result["summary"],
                annual=result["annual"],
                without_year=result["without_year"],
                rows=compact,
            )
    (out / "scores.csv").write_bytes(csv_table(scores))
    (out / "predictions.csv").write_bytes(csv_table(predictions))
    template = Path(__file__).with_name("crop_comparison_report.html").read_text(encoding="utf-8")
    payload = _json(dict(studies=studies, names=names, methods=compare.METHODS)).decode()
    (out / "bilan.html").write_text(
        template.replace("__REPORT_DATA__", payload.replace("<", r"\u003c")), encoding="utf-8"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phases47-51"))
    build(cli.parse_args().output)
